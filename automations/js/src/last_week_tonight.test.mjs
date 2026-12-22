import { afterEach, describe, expect, it } from "vitest"

import { loadGitHubInfo, main } from "./last_week_tonight.mjs"

function createMockCore() {
  const infos = []
  const errors = []
  const failed = []

  return {
    infos,
    errors,
    failed,
    info(msg) {
      infos.push(msg)
    },
    error(msg) {
      errors.push(msg)
    },
    setFailed(msg) {
      failed.push(msg)
    },
  }
}

describe("last_week_tonight", () => {
  const origUsername = process.env.MAKE_USERNAME
  const origPassword = process.env.MAKE_PASSWORD

  afterEach(() => {
    if (origUsername === undefined) {
      delete process.env.MAKE_USERNAME
    } else {
      process.env.MAKE_USERNAME = origUsername
    }
    if (origPassword === undefined) {
      delete process.env.MAKE_PASSWORD
    } else {
      process.env.MAKE_PASSWORD = origPassword
    }
  })

  it("loads org and repos from automations/data/github.yml", () => {
    const info = loadGitHubInfo()
    expect(info.org).toBe("WordPress")
    expect(info.repos).toEqual(["openverse", "openverse-infrastructure"])
  })

  it("fails gracefully when Make credentials are missing", async () => {
    delete process.env.MAKE_USERNAME
    delete process.env.MAKE_PASSWORD

    const core = createMockCore()
    let searchCalled = false
    const octokit = {
      rest: {
        search: {
          async issuesAndPullRequests() {
            searchCalled = true
            return { data: { items: [] } }
          },
        },
      },
    }

    await main(octokit, core, {
      fetchFn: async () => {
        throw new Error("fetch should not be called")
      },
    })

    expect(searchCalled).toBe(false)
    expect(core.errors).toEqual([
      'Make site username "MAKE_USERNAME" is required.',
      'Make site application password "MAKE_PASSWORD" is required.',
    ])
    expect(core.failed).toEqual(["Missing required Make site credentials."])
  })

  it("exits without posting when no stack-labeled issues or PRs exist", async () => {
    process.env.MAKE_USERNAME = "bot"
    process.env.MAKE_PASSWORD = "secret"

    const core = createMockCore()
    const queries = []
    let fetchCalled = false

    const octokit = {
      rest: {
        search: {
          async issuesAndPullRequests({ q }) {
            queries.push(q)
            return {
              data: {
                items: [
                  {
                    number: 1,
                    title: "Unlabeled item",
                    html_url: "https://github.com/WordPress/openverse/issues/1",
                    labels: [{ name: "bug" }],
                  },
                ],
              },
            }
          },
        },
      },
    }

    await main(octokit, core, {
      now: new Date("2026-12-23T00:00:00.000Z"),
      fetchFn: async () => {
        fetchCalled = true
        return { status: 201, json: async () => ({}) }
      },
    })

    expect(queries).toHaveLength(4)
    expect(fetchCalled).toBe(false)
    expect(core.infos).toContain("Nothing to post about, exiting.")
    expect(core.failed).toEqual([])
  })

  it("formats stack-grouped HTML and posts weekly report with Basic auth", async () => {
    process.env.MAKE_USERNAME = "make-user"
    process.env.MAKE_PASSWORD = "app-password"

    const core = createMockCore()
    const requests = []

    const octokit = {
      rest: {
        search: {
          async issuesAndPullRequests({ q }) {
            if (
              q.includes("repo:WordPress/openverse ") &&
              q.includes("is:pr")
            ) {
              return {
                data: {
                  items: [
                    {
                      number: 20,
                      title: "Fix <api> & cache",
                      html_url:
                        "https://github.com/WordPress/openverse/pull/20",
                      labels: [{ name: "🧱 stack: api" }],
                    },
                    {
                      number: 10,
                      title: "Update UI",
                      html_url:
                        "https://github.com/WordPress/openverse/pull/10",
                      labels: [{ name: "🧱 stack: frontend" }],
                    },
                  ],
                },
              }
            }
            if (
              q.includes("repo:WordPress/openverse ") &&
              q.includes("is:issue")
            ) {
              return {
                data: {
                  items: [
                    {
                      number: 5,
                      title: "Cleanup workflow",
                      html_url:
                        "https://github.com/WordPress/openverse/issues/5",
                      labels: [{ name: "🧱 stack: mgmt" }],
                    },
                  ],
                },
              }
            }
            return { data: { items: [] } }
          },
        },
      },
    }

    await main(octokit, core, {
      now: new Date("2026-12-23T00:00:00.000Z"),
      fetchFn: async (url, init) => {
        requests.push({ url, init })
        return {
          status: 201,
          json: async () => ({ id: 999 }),
        }
      },
    })

    expect(requests).toHaveLength(1)
    expect(requests[0].url).toBe(
      "https://make.wordpress.org/openverse/wp-json/wp/v2/posts"
    )
    expect(requests[0].init.method).toBe("POST")
    expect(requests[0].init.headers.Authorization).toBe(
      `Basic ${Buffer.from("make-user:app-password").toString("base64")}`
    )

    const body = JSON.parse(requests[0].init.body)
    expect(body.title).toBe("A week in Openverse: 2026-12-16 - 2026-12-23")
    expect(body.slug).toBe("last-week-openverse-2026-12-16-2026-12-23")
    expect(body.content).toContain("<h4>API</h4>")
    expect(body.content).toContain("<h4>Frontend</h4>")
    expect(body.content).toContain("<h4>Management</h4>")
    expect(body.content).toContain("Fix &lt;api&gt; &amp; cache")
    expect(core.failed).toEqual([])
  })

  it("marks job as failed when Make site returns non-201 status", async () => {
    process.env.MAKE_USERNAME = "make-user"
    process.env.MAKE_PASSWORD = "app-password"

    const core = createMockCore()
    const octokit = {
      rest: {
        search: {
          async issuesAndPullRequests({ q }) {
            if (
              q.includes("repo:WordPress/openverse ") &&
              q.includes("is:pr")
            ) {
              return {
                data: {
                  items: [
                    {
                      number: 1,
                      title: "PR",
                      html_url: "https://github.com/WordPress/openverse/pull/1",
                      labels: [{ name: "🧱 stack: api" }],
                    },
                  ],
                },
              }
            }
            return { data: { items: [] } }
          },
        },
      },
    }

    await main(octokit, core, {
      now: new Date("2026-12-23T00:00:00.000Z"),
      fetchFn: async () => ({
        status: 500,
        json: async () => ({ message: "error" }),
      }),
    })

    expect(core.failed).toEqual(["Create post request failed. See the logs."])
  })
})
