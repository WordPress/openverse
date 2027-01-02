import { describe, expect, it } from "vitest"

import { getTargetColumn, main } from "./issues.mjs"

const COLUMNS = {
  Backlog: "📥 Backlog",
  ToDo: "📅 To Do",
  InProgress: "🏗 In Progress",
  Blocked: "⛔ Blocked",
  Done: "✅ Done",
  Discarded: "🗑 Discarded",
}

const STATUS_OPTION_IDS = {
  [COLUMNS.Backlog]: "opt-backlog",
  [COLUMNS.ToDo]: "opt-todo",
  [COLUMNS.InProgress]: "opt-inprogress",
  [COLUMNS.Blocked]: "opt-blocked",
  [COLUMNS.Done]: "opt-done",
  [COLUMNS.Discarded]: "opt-discarded",
}

const PRIORITY_OPTION_IDS = {
  "🟥 priority: critical": "opt-crit",
  "🟧 priority: high": "opt-high",
  "🟨 priority: medium": "opt-med",
  "🟩 priority: low": "opt-low",
}

function createMockCore() {
  return {
    info() {},
    debug() {},
    warning() {},
    error() {},
  }
}

function createHarness({
  eventAction,
  issue,
  label,
  initialCardStatus = null,
}) {
  const previousEventAction = process.env.EVENT_ACTION
  process.env.EVENT_ACTION = eventAction

  const moves = []
  const priorityUpdates = []

  const octokit = {
    async graphql(query, variables) {
      if (query.includes("query getProjectId")) {
        return {
          organization: {
            projectV2: {
              id: "proj-backlog",
              fields: {
                nodes: [
                  {
                    id: "field-status",
                    name: "Status",
                    options: Object.entries(STATUS_OPTION_IDS).map(
                      ([name, id]) => ({ id, name })
                    ),
                  },
                  {
                    id: "field-priority",
                    name: "Priority",
                    options: Object.entries(PRIORITY_OPTION_IDS).map(
                      ([name, id]) => ({ id, name })
                    ),
                  },
                ],
              },
            },
          },
        }
      }

      if (query.includes("mutation addCard")) {
        return {
          addProjectV2ItemById: {
            item: {
              id: "card-1",
              fieldValueByName: initialCardStatus
                ? { name: initialCardStatus }
                : null,
            },
          },
        }
      }

      if (query.includes("mutation setCustomChoiceField")) {
        if (variables.fieldId === "field-status") {
          const dest = Object.entries(STATUS_OPTION_IDS).find(
            ([, id]) => id === variables.optionId
          )?.[0]
          moves.push(dest)
        } else if (variables.fieldId === "field-priority") {
          const prio = Object.entries(PRIORITY_OPTION_IDS).find(
            ([, id]) => id === variables.optionId
          )?.[0]
          priorityUpdates.push(prio)
        }
        return {
          updateProjectV2ItemFieldValue: {
            projectV2Item: { id: variables.itemId },
          },
        }
      }

      throw new Error(`Unexpected GraphQL query: ${query}`)
    },
  }

  const context = {
    payload: {
      issue,
      label,
    },
  }

  return {
    moves,
    priorityUpdates,
    async run() {
      try {
        await main(octokit, createMockCore(), context)
      } finally {
        if (previousEventAction === undefined) {
          delete process.env.EVENT_ACTION
        } else {
          process.env.EVENT_ACTION = previousEventAction
        }
      }
    },
  }
}

describe("project_automation/issues", () => {
  it("moves an opened critical issue directly to To Do in a single move", async () => {
    const harness = createHarness({
      eventAction: "opened",
      issue: {
        number: 101,
        node_id: "issue-101",
        state: "open",
        labels: [{ name: "🟥 priority: critical" }],
      },
    })

    await harness.run()

    expect(harness.priorityUpdates).toEqual(["🟥 priority: critical"])
    expect(harness.moves).toEqual([COLUMNS.ToDo])
  })

  it("moves an opened blocked and critical issue directly to Blocked without moving to To Do", async () => {
    const harness = createHarness({
      eventAction: "opened",
      issue: {
        number: 102,
        node_id: "issue-102",
        state: "open",
        labels: [
          { name: "⛔ status: blocked" },
          { name: "🟥 priority: critical" },
        ],
      },
    })

    await harness.run()

    expect(harness.priorityUpdates).toEqual(["🟥 priority: critical"])
    expect(harness.moves).toEqual([COLUMNS.Blocked])
  })

  it("moves a critical issue labeled as blocked to Blocked and keeps it there", async () => {
    const harness = createHarness({
      eventAction: "labeled",
      label: { name: "⛔ status: blocked" },
      initialCardStatus: COLUMNS.ToDo,
      issue: {
        number: 103,
        node_id: "issue-103",
        state: "open",
        labels: [
          { name: "🟥 priority: critical" },
          { name: "⛔ status: blocked" },
        ],
      },
    })

    await harness.run()

    expect(harness.priorityUpdates).toEqual(["🟥 priority: critical"])
    expect(harness.moves).toEqual([COLUMNS.Blocked])
  })

  it("moves an unblocked critical issue directly to To Do without intermediate Backlog move", async () => {
    const harness = createHarness({
      eventAction: "unlabeled",
      label: { name: "⛔ status: blocked" },
      initialCardStatus: COLUMNS.Blocked,
      issue: {
        number: 104,
        node_id: "issue-104",
        state: "open",
        labels: [{ name: "🟥 priority: critical" }],
      },
    })

    await harness.run()

    expect(harness.priorityUpdates).toEqual(["🟥 priority: critical"])
    expect(harness.moves).toEqual([COLUMNS.ToDo])
  })

  it("does not move a critical In Progress issue when an unrelated label is added", async () => {
    const harness = createHarness({
      eventAction: "labeled",
      label: { name: "💻 aspect: code" },
      initialCardStatus: COLUMNS.InProgress,
      issue: {
        number: 105,
        node_id: "issue-105",
        state: "open",
        labels: [
          { name: "🟥 priority: critical" },
          { name: "💻 aspect: code" },
        ],
      },
    })

    await harness.run()

    expect(harness.priorityUpdates).toEqual(["🟥 priority: critical"])
    expect(harness.moves).toEqual([])
  })

  it("skips redundant move when labeling critical on an issue already in To Do", async () => {
    const harness = createHarness({
      eventAction: "labeled",
      label: { name: "🟥 priority: critical" },
      initialCardStatus: COLUMNS.ToDo,
      issue: {
        number: 106,
        node_id: "issue-106",
        state: "open",
        labels: [{ name: "🟥 priority: critical" }],
      },
    })

    await harness.run()

    expect(harness.priorityUpdates).toEqual(["🟥 priority: critical"])
    expect(harness.moves).toEqual([])
  })

  it("moves a Backlog issue once to To Do when labeled critical", async () => {
    const harness = createHarness({
      eventAction: "labeled",
      label: { name: "🟥 priority: critical" },
      initialCardStatus: COLUMNS.Backlog,
      issue: {
        number: 107,
        node_id: "issue-107",
        state: "open",
        labels: [{ name: "🟥 priority: critical" }],
      },
    })

    await harness.run()

    expect(harness.priorityUpdates).toEqual(["🟥 priority: critical"])
    expect(harness.moves).toEqual([COLUMNS.ToDo])
  })

  it("resolves closed, assigned, and unblocked closed states via getTargetColumn", () => {
    const board = { columns: COLUMNS }

    expect(
      getTargetColumn(
        "closed",
        { state: "closed", state_reason: "completed", labels: [] },
        { id: "c1", status: COLUMNS.InProgress },
        board
      )
    ).toBe(COLUMNS.Done)
    expect(
      getTargetColumn(
        "closed",
        { state: "closed", state_reason: "not_planned", labels: [] },
        { id: "c1", status: COLUMNS.Backlog },
        board
      )
    ).toBe(COLUMNS.Discarded)
    expect(
      getTargetColumn(
        "assigned",
        { state: "open", labels: [] },
        { id: "c1", status: COLUMNS.Backlog },
        board
      )
    ).toBe(COLUMNS.ToDo)
    expect(
      getTargetColumn(
        "assigned",
        { state: "open", labels: [{ name: "⛔ status: blocked" }] },
        { id: "c1", status: COLUMNS.Backlog },
        board
      )
    ).toBeNull()
    expect(
      getTargetColumn(
        "unlabeled",
        {
          state: "closed",
          state_reason: "completed",
          labels: [{ name: "🟥 priority: critical" }],
        },
        { id: "c1", status: COLUMNS.Blocked },
        board,
        { name: "⛔ status: blocked" }
      )
    ).toBe(COLUMNS.Done)
  })
})
