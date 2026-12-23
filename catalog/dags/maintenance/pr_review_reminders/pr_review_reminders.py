import datetime
import logging
from collections import defaultdict
from dataclasses import dataclass

from airflow.sdk import task
from requests import HTTPError

from common.github import GitHubAPI


logger = logging.getLogger(__name__)


REPOSITORIES = [
    "openverse",
    "openverse-infrastructure",
]
MAINTAINER_TEAM = "openverse-maintainers"
OPENVERSE_BOT = "openverse-bot"
BOT_ACCOUNTS = {OPENVERSE_BOT, "renovate", "dependabot[bot]"}


class Urgency:
    @dataclass
    class Urgency:
        label: str
        days: int

    CRITICAL = Urgency("critical", 1)
    HIGH = Urgency("high", 2)
    CONTRIBUTOR = Urgency("contributor", 3)
    MEDIUM = Urgency("medium", 4)
    LOW = Urgency("low", 5)

    @classmethod
    def for_pr(cls, pr: dict, maintainers: set[str]) -> Urgency | None:
        # All contributor PRs should be treated as a special case
        if pr["user"]["login"] not in maintainers:
            return cls.CONTRIBUTOR

        priority_labels = [
            label["name"]
            for label in pr["labels"]
            if "priority" in label["name"].lower()
        ]
        if not priority_labels:
            logger.error(f"Found unlabeled PR ({pr['html_url']}). Skipping!")
            return None

        priority_label = priority_labels[0]

        if "critical" in priority_label:
            return cls.CRITICAL
        elif "high" in priority_label:
            return cls.HIGH
        elif "medium" in priority_label:
            return cls.MEDIUM
        elif "low" in priority_label:
            return cls.LOW


@dataclass
class ReviewDelta:
    urgency: Urgency.Urgency
    days: int


@task
def get_maintainers(github_pat: str) -> set[str]:
    gh = GitHubAPI(github_pat)
    maintainer_info = gh.get_team_members(MAINTAINER_TEAM)
    maintainers = {member["login"] for member in maintainer_info} | BOT_ACCOUNTS
    return maintainers


def days_without_weekends(
    today: datetime.datetime, updated_at: datetime.datetime
) -> int:
    """
    Return the number of days between two dates, excluding weekends.

    Adapted from:
    <https://stackoverflow.com/a/3615984> CC BY-SA 2.5
    """
    if today.weekday() == 0 and (today - updated_at).days < 3:
        # shortcut mondays to 0 if last updated on the weekend
        return 0

    daygenerator = (
        updated_at + datetime.timedelta(x + 1) for x in range((today - updated_at).days)
    )
    return sum(1 for day in daygenerator if day.weekday() < 5)


def parse_gh_date(d) -> datetime.datetime:
    return datetime.datetime.fromisoformat(d.rstrip("Z"))


def get_urgency_if_urgent(
    gh: GitHubAPI,
    pr: dict,
    maintainers: set[str],
    events: list[dict] | None = None,
) -> ReviewDelta | None:
    if events is None:
        events = gh.get_issue_events(base_repo_name(pr), pr["number"])
    ready_for_review_date = pr["created_at"]
    for event in reversed(events):
        # Find the latest "ready_for_review" event.
        # We don't need to check for or stop if we
        # find a draft event because drafted PRs are
        # already filtered out at this point. Any draft
        # events present in the events list would
        # be further back in time than the latest
        # (and therefore relevant) ready_for_review
        # event will appear before we reach any
        # draft events.
        if event["event"] == "ready_for_review":
            ready_for_review_date = event["created_at"]
            break

    urgency_base_date = parse_gh_date(ready_for_review_date)
    today = datetime.datetime.now()
    pr_urgency = Urgency.for_pr(pr, maintainers)
    if pr_urgency is None:
        return None

    days = days_without_weekends(today, urgency_base_date)

    return ReviewDelta(pr_urgency, days) if days >= pr_urgency.days else None


COMMENT_MARKER = (
    "This reminder is being automatically generated due to the urgency configuration."
)


COMMENT_TEMPLATE = (
    """\
Based on the {urgency_label} urgency of this PR, the following reviewers are being \
gently reminded to review this PR:

{user_logins}
"""
    f"{COMMENT_MARKER}"
    """

Excluding weekend[^1] days, this PR was ready for review {days_ready_for_review} \
day(s) ago. PRs labelled with {urgency_label} urgency are expected to be reviewed \
within {urgency_days} weekday(s)[^2].

@{pr_author}, if this PR is not ready for a review, please draft it to \
prevent reviewers from getting further unnecessary pings.

[^1]: Specifically, Saturday and Sunday.
[^2]: For the purpose of these reminders we treat Monday - Friday as weekdays. \
Please note that the operation that generates these reminders runs at midnight \
UTC on Monday - Friday. This means that depending on your timezone, \
you may be pinged outside of the expected range.
"""
)


def get_originally_requested_reviewers(events: list[dict]) -> list[str]:
    """Return reviewer logins requested via PR events, excluding removed requests."""
    requested: list[str] = []
    for event in events:
        event_name = event.get("event")
        reviewer = event.get("requested_reviewer")
        if not reviewer or "login" not in reviewer:
            continue
        login = reviewer["login"]
        if event_name == "review_requested":
            if login not in requested:
                requested.append(login)
        elif event_name == "review_request_removed" and login in requested:
            requested.remove(login)
    return requested


def get_reviewers_to_ping(
    pr: dict, events: list[dict], existing_reviews: list[dict]
) -> list[str]:
    """
    Determine which reviewers should be pinged for an urgent PR.

    Includes currently requested reviewers plus any originally requested
    reviewers whose latest review is comment-only (`COMMENTED`) when the PR
    has been updated after that review was submitted.
    """
    reviewers_to_ping = [req["login"] for req in pr["requested_reviewers"]]
    pr_author = pr["user"]["login"]

    latest_reviews: dict[str, dict] = {}
    for review in existing_reviews:
        reviewer = (review.get("user") or {}).get("login")
        submitted_at = review.get("submitted_at")
        if not reviewer or reviewer == pr_author or not submitted_at:
            continue
        prev = latest_reviews.get(reviewer)
        if prev is None or parse_gh_date(submitted_at) >= parse_gh_date(
            prev["submitted_at"]
        ):
            latest_reviews[reviewer] = review

    pr_updated_at = parse_gh_date(pr["updated_at"])
    for login in get_originally_requested_reviewers(events):
        if login in reviewers_to_ping:
            continue
        latest_review = latest_reviews.get(login)
        if (
            latest_review is not None
            and latest_review.get("state") == "COMMENTED"
            and pr_updated_at > parse_gh_date(latest_review["submitted_at"])
        ):
            reviewers_to_ping.append(login)

    return reviewers_to_ping


def build_comment(
    review_delta: ReviewDelta, pr: dict, reviewers_to_ping: list[str] | None = None
):
    if reviewers_to_ping is None:
        reviewers_to_ping = [req["login"] for req in pr["requested_reviewers"]]
    user_handles = [f"@{login}" for login in reviewers_to_ping]
    return user_handles, COMMENT_TEMPLATE.format(
        urgency_label=review_delta.urgency.label,
        urgency_days=review_delta.urgency.days,
        user_logins="\n".join(user_handles),
        days_ready_for_review=review_delta.days,
        pr_author=pr["user"]["login"],
    )


def base_repo_name(pr: dict):
    return pr["base"]["repo"]["name"]


def get_branch_protection(
    gh: GitHubAPI, repo: str, branch_name: str, cache: dict
) -> dict:
    if branch_name not in cache[repo]:
        cache[repo][branch_name] = gh.get_branch_protection(repo, branch_name)

    return cache[repo][branch_name]


def get_min_required_approvals(
    gh: GitHubAPI, pr: dict, branch_protection_cache: dict
) -> int:
    repo = base_repo_name(pr)
    branch_name = pr["base"]["ref"]

    try:
        branch_protection_rules = get_branch_protection(
            gh, repo, branch_name, branch_protection_cache
        )
    except HTTPError as e:
        # If the base branch does not have protection rules, the request
        # above will 404. In that case, fall back to the rules for `main`
        # as a safe default.
        if e.response is not None and e.response.status_code == 404:
            branch_protection_rules = get_branch_protection(
                gh, repo, "main", branch_protection_cache
            )
        else:
            raise e

    if "required_pull_request_reviews" not in branch_protection_rules:
        # This can happen in the rare case where a PR is multiple branches deep,
        # e.g. it depends on a branch which depends on a branch which depends on main.
        # In that case, default to the rules for `main` as a safe default.
        branch_protection_rules = get_branch_protection(
            gh, repo, "main", branch_protection_cache
        )

    return branch_protection_rules["required_pull_request_reviews"][
        "required_approving_review_count"
    ]


@task(task_id="pr_review_reminder_operator")
def post_reminders(maintainers: set[str], github_pat: str, dry_run: bool):
    gh = GitHubAPI(github_pat)
    # Build a new cache for each DAG run so that changes to repository branch settings
    # are reflected "by the next DAG run". Caching them at the run level also ensures
    # that all evaluations for pings happen with the same settings, preventing changes
    # during a run from causing PRs to receive different treatment, which could
    # produce confusing results we might interpret as a bug rather than just a delay.
    branch_protection_cache = defaultdict(dict)

    open_prs = []
    for repo in REPOSITORIES:
        open_prs += [pr for pr in gh.get_open_prs(repo) if not pr["draft"]]

    urgent_prs = []
    for pr in open_prs:
        events = gh.get_issue_events(base_repo_name(pr), pr["number"])
        review_delta = get_urgency_if_urgent(gh, pr, maintainers, events=events)
        if review_delta:
            urgent_prs.append((pr, review_delta, events))

    to_ping = []
    for pr, review_delta, events in urgent_prs:
        repo = base_repo_name(pr)
        previous_comments = gh.get_issue_comments(repo, pr["number"])

        reminder_comments = [
            comment
            for comment in previous_comments
            if (
                comment["user"]["login"] == OPENVERSE_BOT
                and COMMENT_MARKER in comment["body"]
            )
        ]

        # While this version of the DAG will only ever allow a single
        # current reminder comment to exist, we still need to split this out
        # so that comments left by previous iterations will still get picked
        # up, read as current or not, and also recorded for deletion by the
        # script so that the final step can delete all but the most recently
        # left reminder comment.
        current_reminder = next(
            iter(
                [
                    r
                    for r in reminder_comments
                    if parse_gh_date(r["created_at"]) > parse_gh_date(pr["updated_at"])
                ]
            ),
            None,
        )

        if current_reminder:
            continue

        existing_reviews = gh.get_pull_reviews(repo, pr["number"])

        approved_reviews = [r for r in existing_reviews if r["state"] == "APPROVED"]
        if len(approved_reviews) >= get_min_required_approvals(
            gh, pr, branch_protection_cache
        ):
            # if PR already has sufficient reviews to be merged, do not ping
            # the requested reviewers.
            continue

        reviewers_to_ping = get_reviewers_to_ping(pr, events, existing_reviews)
        if not reviewers_to_ping:
            # no requested or comment-only reviewers to ping
            continue

        to_ping.append(
            (
                pr,
                review_delta,
                reminder_comments,
                reviewers_to_ping,
            )
        )

    for pr, review_delta, previous_comments, reviewers_to_ping in to_ping:
        user_handles, comment_body = build_comment(review_delta, pr, reviewers_to_ping)

        logger.info(f"Pinging {', '.join(user_handles)} to review {pr['title']}")
        if not dry_run:
            gh.post_issue_comment(base_repo_name(pr), pr["number"], comment_body)
            for comment in previous_comments:
                gh.delete_issue_comment(base_repo_name(pr), comment["id"])

    if dry_run:
        logger.info(
            "This was a dry run. None of the pings listed above were actually sent."
        )
