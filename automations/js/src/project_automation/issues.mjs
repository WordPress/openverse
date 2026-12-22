import { getBoard } from "../utils/projects.mjs"

/**
 * Find the issue's priority label name, if any.
 *
 * @param issue {Issue} the issue whose labels to inspect
 * @returns {string | undefined} the priority label name
 */
export function getIssuePriority(issue) {
  return issue.labels.find((label) => label.name.includes("priority"))?.name
}

/**
 * Set the "Priority" custom field based on the issue's labels.
 *
 * @param core {import('@actions/core')} GitHub Actions toolkit, for logging
 * @param issue {Issue} the issue for which to set the "Priority" custom field
 * @param backlogBoard {Project} the project board for issues
 * @param issueCard {Card} the card for the issue to sync
 * @param priority {string | undefined} precomputed priority label name
 */
async function syncPriority(
  core,
  issue,
  backlogBoard,
  issueCard,
  priority = getIssuePriority(issue)
) {
  core.info(`Syncing priority for issue "${issue.number}".`)
  core.debug(`Priority: ${priority}`)

  if (priority) {
    await backlogBoard.setCustomChoiceField(issueCard.id, "Priority", priority)
  }
}

/**
 * Determine the single destination column for an issue card based on all
 * relevant factors (event action, issue state, labels, priority, and current
 * card status), or `null` if the card should not be moved.
 *
 * @param eventAction {string | undefined} the GitHub issue event action
 * @param issue {Issue} the issue payload
 * @param card {Card} the project card for the issue
 * @param backlogBoard {Project} the project board for issues
 * @param label {{ name?: string } | undefined} the label added/removed for label events
 * @returns {string | null} the destination column name, or `null` for no move
 */
export function getTargetColumn(eventAction, issue, card, backlogBoard, label) {
  const { columns } = backlogBoard
  const isBlocked = issue.labels.some(
    (issueLabel) => issueLabel.name === "⛔ status: blocked"
  )
  const isCritical = getIssuePriority(issue) === "🟥 priority: critical"

  switch (eventAction) {
    case "opened":
    case "reopened": {
      if (isBlocked) {
        return columns.Blocked
      }
      if (isCritical) {
        return columns.ToDo
      }
      return columns.Backlog
    }

    case "closed": {
      return issue.state_reason === "completed"
        ? columns.Done
        : columns.Discarded
    }

    case "assigned": {
      if (!isBlocked && card.status === columns.Backlog) {
        return columns.ToDo
      }
      return null
    }

    case "labeled": {
      if (label?.name === "⛔ status: blocked") {
        return columns.Blocked
      }
      if (
        label?.name === "🟥 priority: critical" &&
        !isBlocked &&
        issue.state !== "closed" &&
        (card.status == null || card.status === columns.Backlog)
      ) {
        return columns.ToDo
      }
      return null
    }

    case "unlabeled": {
      if (label?.name !== "⛔ status: blocked") {
        return null
      }
      if (issue.state === "closed") {
        return issue.state_reason === "completed"
          ? columns.Done
          : columns.Discarded
      }
      return isCritical ? columns.ToDo : columns.Backlog
    }

    default: {
      return null
    }
  }
}

/**
 * This is the entrypoint of the script.
 *
 * @param octokit {import('@octokit/rest').Octokit} the Octokit instance to use
 * @param core {import('@actions/core')} GitHub Actions toolkit, for logging
 * @param context {import('@actions/github').context} info about the current event
 */
export const main = async (octokit, core, context) => {
  core.info("Starting script `issues.mjs`.")

  const { EVENT_ACTION: eventAction } = process.env
  core.debug(`Event action: ${eventAction}`)

  const issue = context.payload.issue
  core.debug(`Issue node ID: ${issue.node_id}`)

  const label = context.payload.label
  core.info("Issue details:", issue)

  if (
    issue.labels.some((issueLabel) => issueLabel.name === "🧭 project: thread")
  ) {
    core.warning("Issue is a project thread. Exiting.")
    return
  }

  const backlogBoard = await getBoard(octokit, core, "Backlog")

  // Create new, or get the existing, card for the current issue.
  const card = await backlogBoard.addCard(issue.node_id)
  core.debug(`Issue card ID: ${card.id}`)

  const priority = getIssuePriority(issue)
  if (
    eventAction === "opened" ||
    eventAction === "reopened" ||
    eventAction === "labeled" ||
    eventAction === "unlabeled"
  ) {
    await syncPriority(core, issue, backlogBoard, card, priority)
  }

  const destColumn = getTargetColumn(
    eventAction,
    issue,
    card,
    backlogBoard,
    label
  )
  if (destColumn && destColumn !== card.status) {
    if (destColumn === backlogBoard.columns.Blocked) {
      core.info("Moving blocked issue to Blocked column.")
    } else if (destColumn === backlogBoard.columns.Done) {
      core.info("Issue was closed as completed.")
    } else if (destColumn === backlogBoard.columns.Discarded) {
      core.info("Issue was closed as discarded.")
    } else if (
      destColumn === backlogBoard.columns.ToDo &&
      priority === "🟥 priority: critical"
    ) {
      core.info('Moving critical issue to "📅 To Do" column.')
    }
    await backlogBoard.moveCard(card.id, destColumn)
  }
}
