import { RuleTester } from "@typescript-eslint/rule-tester"

import { noComposableInCallback } from "../../src/rules/no-composable-in-callback"

const tester = new RuleTester()

tester.run("no-composable-in-callback", noComposableInCallback, {
  valid: [
    {
      name: "Top-level composable and reactivity calls in setup",
      code: `
        const searchStore = useSearchStore()
        const query = ref("")
        const doubled = computed(() => query.value + query.value)
        watch(query, (next) => {
          console.log(next)
        })
      `,
    },
    {
      name: "Composable calling other composables and reactivity helpers at top level",
      code: `
        export function useExample() {
          const store = useMediaStore()
          const items = toRefs(store)
          const count = computed(() => items.length)
          return { count }
        }
      `,
    },
    {
      name: "Event handler using pre-initialized composable result",
      code: `
        const { sendCustomEvent } = useAnalytics()
        const onClick = () => {
          sendCustomEvent("CLICK", {})
        }
      `,
    },
    {
      name: "Non-composable function starting with lowercase use (e.g., user/used)",
      code: `
        const onSave = () => {
          user()
          used()
        }
      `,
    },
    {
      name: "Member method named use (e.g., app.use) inside callback",
      code: `
        const onInit = () => {
          app.use(plugin)
        }
      `,
    },
    {
      name: "Non-handler functions starting with lowercase on (e.g., once)",
      code: `
        function once() {
          return useSearchStore()
        }
      `,
    },
    {
      name: "Ignored helper functions listed in ignores option",
      code: `
        watch(name, (next) => {
          icon.value = useSprite(next)
        })
      `,
      options: [{ ignores: ["useSprite"] }],
    },
  ],
  invalid: [
    {
      name: "Calling use* composable inside computed callback",
      code: `
        const title = computed(() => {
          const { t } = useI18n()
          return t("hello")
        })
      `,
      errors: [
        {
          messageId: "noComposableInCallback",
          data: { calleeName: "useI18n", contextName: "computed()" },
        },
      ],
    },
    {
      name: "Calling ref/toRefs inside computed getter/setter",
      code: `
        const state = computed({
          get() {
            return ref(0).value
          },
          set(val) {
            toRefs(val)
          },
        })
      `,
      errors: [
        {
          messageId: "noComposableInCallback",
          data: { calleeName: "ref", contextName: "computed()" },
        },
        {
          messageId: "noComposableInCallback",
          data: { calleeName: "toRefs", contextName: "computed()" },
        },
      ],
    },
    {
      name: "Calling composable inside watch callback",
      code: `
        watch(source, () => {
          const store = useMediaStore()
          store.fetch()
        })
      `,
      errors: [
        {
          messageId: "noComposableInCallback",
          data: { calleeName: "useMediaStore", contextName: "watch()" },
        },
      ],
    },
    {
      name: "Calling computed inside watchEffect callback",
      code: `
        watchEffect(() => {
          const derived = computed(() => 1)
          return derived.value
        })
      `,
      errors: [
        {
          messageId: "noComposableInCallback",
          data: { calleeName: "computed", contextName: "watchEffect()" },
        },
      ],
    },
    {
      name: "Calling composable inside on* arrow function event handler",
      code: `
        const onClick = () => {
          const { sendCustomEvent } = useAnalytics()
          sendCustomEvent("CLICK", {})
        }
      `,
      errors: [
        {
          messageId: "noComposableInCallback",
          data: { calleeName: "useAnalytics", contextName: "onClick" },
        },
      ],
    },
    {
      name: "Calling reactive helper inside on* function declaration",
      code: `
        function onSubmit() {
          const form = reactive({ ok: true })
          return form
        }
      `,
      errors: [
        {
          messageId: "noComposableInCallback",
          data: { calleeName: "reactive", contextName: "onSubmit" },
        },
      ],
    },
    {
      name: "Calling composable inside object method on* handler",
      code: `
        const handlers = {
          onChange() {
            return useRoute()
          },
        }
      `,
      errors: [
        {
          messageId: "noComposableInCallback",
          data: { calleeName: "useRoute", contextName: "onChange" },
        },
      ],
    },
    {
      name: "Nested helper inside watch callback calling composable",
      code: `
        watch(id, () => {
          const helper = () => useRouter()
          helper()
        })
      `,
      errors: [
        {
          messageId: "noComposableInCallback",
          data: { calleeName: "useRouter", contextName: "watch()" },
        },
      ],
    },
  ],
})
