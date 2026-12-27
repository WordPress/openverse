import { OpenverseRule } from "../utils/rule-creator"

import type { TSESTree } from "@typescript-eslint/utils"

type Options = readonly [
  {
    ignores?: string[]
  },
]

type MessageIds = "noComposableInCallback"

const messages = {
  noComposableInCallback:
    "Do not call `{{ calleeName }}` inside `{{ contextName }}`. Move composable and reactivity calls to top-level setup scope.",
} as const

const REACTIVE_CALLBACK_CALLS = new Set([
  "computed",
  "watch",
  "watchEffect",
  "watchPostEffect",
  "watchSyncEffect",
])

const REACTIVITY_FUNCTIONS = new Set([
  "computed",
  "customRef",
  "effectScope",
  "reactive",
  "readonly",
  "ref",
  "shallowReactive",
  "shallowReadonly",
  "shallowRef",
  "toRef",
  "toRefs",
  "watch",
  "watchEffect",
  "watchPostEffect",
  "watchSyncEffect",
])

const COMPOSABLE_NAME_REGEX = /^use[A-Z]/
const EVENT_HANDLER_NAME_REGEX = /^on[A-Z]/

type FunctionNode =
  | TSESTree.ArrowFunctionExpression
  | TSESTree.FunctionExpression
  | TSESTree.FunctionDeclaration

/**
 * Returns a human-readable context name if the given function node is a
 * reactive callback (`computed`, `watch`, `watchEffect`, etc.) or an `on*`
 * event handler function; otherwise returns `null`.
 */
function getDisallowedCallbackContext(node: FunctionNode): string | null {
  const parent = node.parent
  if (!parent) {
    return null
  }

  if (
    node.type !== "FunctionDeclaration" &&
    parent.type === "CallExpression" &&
    parent.callee.type === "Identifier" &&
    REACTIVE_CALLBACK_CALLS.has(parent.callee.name) &&
    parent.arguments.includes(node)
  ) {
    return `${parent.callee.name}()`
  }

  // Handle computed({ get() { ... }, set(val) { ... } })
  if (
    node.type !== "FunctionDeclaration" &&
    parent.type === "Property" &&
    parent.value === node &&
    parent.key.type === "Identifier" &&
    (parent.key.name === "get" || parent.key.name === "set") &&
    parent.parent?.type === "ObjectExpression" &&
    parent.parent.parent?.type === "CallExpression" &&
    parent.parent.parent.callee.type === "Identifier" &&
    parent.parent.parent.callee.name === "computed" &&
    parent.parent.parent.arguments.includes(parent.parent)
  ) {
    return "computed()"
  }

  if (
    node.type === "FunctionDeclaration" &&
    node.id &&
    EVENT_HANDLER_NAME_REGEX.test(node.id.name)
  ) {
    return node.id.name
  }

  if (
    node.type !== "FunctionDeclaration" &&
    parent.type === "VariableDeclarator" &&
    parent.init === node &&
    parent.id.type === "Identifier" &&
    EVENT_HANDLER_NAME_REGEX.test(parent.id.name)
  ) {
    return parent.id.name
  }

  if (
    node.type !== "FunctionDeclaration" &&
    parent.type === "Property" &&
    parent.value === node &&
    parent.key.type === "Identifier" &&
    EVENT_HANDLER_NAME_REGEX.test(parent.key.name)
  ) {
    return parent.key.name
  }

  if (
    node.type !== "FunctionDeclaration" &&
    parent.type === "AssignmentExpression" &&
    parent.right === node
  ) {
    if (
      parent.left.type === "Identifier" &&
      EVENT_HANDLER_NAME_REGEX.test(parent.left.name)
    ) {
      return parent.left.name
    }
    if (
      parent.left.type === "MemberExpression" &&
      !parent.left.computed &&
      parent.left.property.type === "Identifier" &&
      EVENT_HANDLER_NAME_REGEX.test(parent.left.property.name)
    ) {
      return parent.left.property.name
    }
  }

  return null
}

function isComposableOrReactivityCall(name: string): boolean {
  return COMPOSABLE_NAME_REGEX.test(name) || REACTIVITY_FUNCTIONS.has(name)
}

export const noComposableInCallback = OpenverseRule<Options, MessageIds>({
  name: "no-composable-in-callback",
  meta: {
    type: "problem",
    docs: {
      description:
        "Disallow calling composables or reactivity helpers inside `computed`, `watch`, or `on*` event handler callbacks.",
      recommended: true,
    },
    schema: [
      {
        type: "object",
        properties: {
          ignores: {
            type: "array",
            items: {
              type: "string",
            },
          },
        },
        additionalProperties: false,
      },
    ],
    messages,
  },
  defaultOptions: [{ ignores: [] }],
  create(context, [options]) {
    const ignoredNames = new Set(options.ignores ?? [])
    const contextStack: (string | null)[] = []

    const enterFunction = (node: FunctionNode) => {
      contextStack.push(getDisallowedCallbackContext(node))
    }

    const exitFunction = () => {
      contextStack.pop()
    }

    const currentDisallowedContext = (): string | null => {
      for (let i = contextStack.length - 1; i >= 0; i--) {
        if (contextStack[i] !== null) {
          return contextStack[i]
        }
      }
      return null
    }

    return {
      ArrowFunctionExpression: enterFunction,
      "ArrowFunctionExpression:exit": exitFunction,
      FunctionExpression: enterFunction,
      "FunctionExpression:exit": exitFunction,
      FunctionDeclaration: enterFunction,
      "FunctionDeclaration:exit": exitFunction,
      CallExpression(node) {
        if (node.callee.type !== "Identifier") {
          return
        }
        const calleeName = node.callee.name
        if (
          ignoredNames.has(calleeName) ||
          !isComposableOrReactivityCall(calleeName)
        ) {
          return
        }
        const contextName = currentDisallowedContext()
        if (contextName) {
          context.report({
            node,
            messageId: "noComposableInCallback",
            data: {
              calleeName,
              contextName,
            },
          })
        }
      },
    }
  },
})
