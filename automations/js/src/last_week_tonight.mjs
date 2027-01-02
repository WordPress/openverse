/**
 * Generate a weekly report of closed issues and merged PRs for each of the
 * Openverse repos.
 */

import { readFileSync } from "fs"
import { dirname, resolve } from "path"
import { fileURLToPath } from "url"

import { escapeHtml } from "./utils/html.mjs"

const __dirname = dirname(fileURLToPath(import.meta.url))
const DEFAULT_GITHUB_DATA_FILE = resolve(__dirname, "../../data/github.yml")

const MAKE_SITE_POSTS_URL =
  "https://make.wordpress.org/openverse/wp-json/wp/v2/posts"

const stackNameMap = {
  api: "API",
  mgmt: "Management",
}

const msInWeeks = (weeks) => weeks * 7 * 24 * 60 * 60 * 1e3

/**
 * Parse `org` and `repos` from the repository metadata YAML file without
 * external runtime dependencies so the script runs directly inside
 * `actions/github-script`.
 *
 * @param {string} [filePath] - path to `automations/data/github.yml`
 * @returns {{ org: string, repos: string[] }}
 */
export function loadGitHubInfo(filePath = DEFAULT_GITHUB_DATA_FILE) {
  const lines = readFileSync(filePath, "utf8").split(/\r?\n/)
  let org = ""
  const repos = []
  let inRepos = false

  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (!line || line.startsWith("#")) {
      continue
    }
    if (line.startsWith("org:")) {
      org = line.slice("org:".length).trim()
      inRepos = false
    } else if (line === "repos:") {
      inRepos = true
    } else if (inRepos && rawLine.startsWith(" ")) {
      const colonIdx = line.indexOf(":")
      if (colonIdx !== -1) {
        repos.push(line.slice(colonIdx + 1).trim())
      }
    } else {
      inRepos = false
    }
  }

  return { org, repos }
}

/**
 * Generate the HTML for one closed issues or merged PRs section.
 *
 * @param {string} title - the title to use for the section
 * @param {{html_url: string, number: number, title: string, labels: {name: string}[]}[]} items - the list of issues/PRs
 * @returns {string[]} - lines of HTML
 */
export const getItemsHtml = (title, items) => {
  if (!items.length) return []

  // Get a unique list of stack labels
  const stacks = [
    ...new Set(
      items
        .flatMap((item) => item.labels) // Flatten all labels into a single array
        .map((label) => label.name) // Extract the name of each label
        .filter((name) => name.startsWith("🧱 stack"))
    ),
  ].sort()

  // Aggregate items by stack
  const itemsByStack = {}

  for (const stack of stacks) {
    const stackName = stack.split(":")[1].trim()
    itemsByStack[stackName] = items
      .filter((item) => item.labels.map((label) => label.name).includes(stack))
      .sort((a, b) => a.number - b.number)
  }

  return [
    `<h3>${title}</h3>`,
    // Produce a list of elements for each stack, then combine them all
    ...Object.entries(itemsByStack)
      .map(([stackName, stackItems]) => [
        `<h4>${stackNameMap[stackName] || stackName.replace(/\b[a-z]/g, (match) => match.toUpperCase())}</h4>`,
        "<ul>",
        ...stackItems.map((item) => {
          const href = item.html_url
          const number = `#${item.number}`
          const itemTitle = escapeHtml(item.title)
          return `<li><a href="${href}">${number}</a>: ${itemTitle}`
        }),
        "</ul>",
      ])
      .flat(),
  ]
}

/**
 * Generate the HTML for the closed issues or merged PRs of one repository.
 *
 * @param {{ org: string, repo: string, mergedPrs: object[], closedIssues: object[] }} params
 * @returns {string[]} - lines of HTML
 */
export const getRepoHtml = ({ org, repo, mergedPrs, closedIssues }) => {
  return [
    `<h2><a href="https://github.com/${org}/${repo}">${repo}</a></h2>`,
    ...getItemsHtml("Merged PRs", mergedPrs),
    ...getItemsHtml("Closed issues", closedIssues),
  ]
}

/**
 * Post the activities to the Make site.
 *
 * @param {{
 *   org: string,
 *   activities: {
 *     repo: string,
 *     mergedPrs: {html_url: string, number: number, title: string, labels: {name: string}[]}[],
 *     closedIssues: {html_url: string, number: number, title: string, labels: {name: string}[]}[]
 *   }[],
 *   startDate: string,
 *   endDate: string,
 *   username: string,
 *   password: string,
 *   fetchFn?: typeof fetch
 * }} params
 * @returns {Promise<Response>}
 */
const postActivities = ({
  org,
  activities,
  startDate,
  endDate,
  username,
  password,
  fetchFn = fetch,
}) => {
  const report = activities
    .map((activity) => getRepoHtml({ org, ...activity }))
    .flat()
    .join("\n")

  const token = Buffer.from(`${username}:${password}`).toString("base64")

  return fetchFn(MAKE_SITE_POSTS_URL, {
    method: "POST",
    headers: {
      Authorization: `Basic ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      title: `A week in Openverse: ${startDate} - ${endDate}`,
      slug: `last-week-openverse-${startDate}-${endDate}`,
      excerpt: `The developments in Openverse between ${startDate} and ${endDate}`,
      content: report,
      status: "publish",
      tags: [
        3, // openverse
        5, // week-in-openverse
      ],
    }),
  })
}

const hasStackLabel = (item) =>
  item.labels.some((label) => label.name.startsWith("🧱 stack"))

/**
 * Generate and publish the weekly Openverse report.
 *
 * @param {import('@octokit/rest').Octokit} octokit - the Octokit instance to use
 * @param {import('@actions/core')} core - GitHub Actions toolkit, for logging
 * @param {{ now?: Date, fetchFn?: typeof fetch, githubDataFile?: string }} [options]
 */
export const main = async (
  octokit,
  core,
  {
    now = new Date(),
    fetchFn = fetch,
    githubDataFile = DEFAULT_GITHUB_DATA_FILE,
  } = {}
) => {
  core.info("Starting script `last_week_tonight.mjs`.")

  /** the username for the Make site account making the post */
  const username = process.env.MAKE_USERNAME
  /** the application password, not login password, for the Make site */
  const password = process.env.MAKE_PASSWORD

  if (!username) {
    core.error('Make site username "MAKE_USERNAME" is required.')
  }
  if (!password) {
    core.error('Make site application password "MAKE_PASSWORD" is required.')
  }
  if (!(username && password)) {
    core.setFailed("Missing required Make site credentials.")
    return
  }

  const { org, repos } = loadGitHubInfo(githubDataFile)

  // End date is always today
  const [endDate] = now.toISOString().split("T")
  // Start date is one week before today
  const [startDate] = new Date(now.getTime() - msInWeeks(1))
    .toISOString()
    .split("T")

  const mergedPrsQ = (repo) =>
    `repo:${org}/${repo} is:pr is:merged merged:>=${startDate}`
  const closedIssuesQ = (repo) =>
    `repo:${org}/${repo} is:issue is:closed closed:>=${startDate}`

  const reportData = []
  for (const repo of repos) {
    const closedIssues = (
      await octokit.rest.search.issuesAndPullRequests({
        q: closedIssuesQ(repo),
      })
    ).data.items.filter(hasStackLabel)
    const mergedPrs = (
      await octokit.rest.search.issuesAndPullRequests({
        q: mergedPrsQ(repo),
      })
    ).data.items.filter(hasStackLabel)
    if (closedIssues.length || mergedPrs.length) {
      reportData.push({ repo, closedIssues, mergedPrs })
    }
  }

  if (!reportData.length) {
    core.info("Nothing to post about, exiting.")
    return
  }

  const res = await postActivities({
    org,
    activities: reportData,
    startDate,
    endDate,
    username,
    password,
    fetchFn,
  })
  if (res.status !== 201) {
    core.setFailed("Create post request failed. See the logs.")
    return
  }
  const data = await res.json()
  core.info(JSON.stringify(data, null, 2))
}
