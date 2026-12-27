# `no-composable-in-callback`

Disallows calling Vue composables (`use*`) or reactivity primitives (`computed`,
`ref`, `reactive`, `toRefs`, etc.) inside reactive callbacks (`computed`,
`watch`, `watchEffect`, etc.) and `on*` event handler functions.

Re-creating refs or invoking composables repeatedly inside reactive callbacks or
event handlers can leak reactive effects and allocate uncollected state on each
invocation. Instead, initialize composables and refs at the top level of
`setup()` or the enclosing composable function.

## Rule Details

Examples of **incorrect** code using this rule:

````{admonition} Incorrect
:class: error

```ts
const title = computed(() => {
  const { t } = useI18n()
  return t("hello")
})

watch(source, () => {
  const store = useMediaStore()
  store.fetch()
})

const onClick = () => {
  const { sendCustomEvent } = useAnalytics()
  sendCustomEvent("CLICK", {})
}
```
````

Examples of **correct** code using this rule:

````{admonition} Correct
:class: tip

```ts
const { t } = useI18n()
const store = useMediaStore()
const { sendCustomEvent } = useAnalytics()

const title = computed(() => t("hello"))

watch(source, () => {
  store.fetch()
})

const onClick = () => {
  sendCustomEvent("CLICK", {})
}
```
````

## Options

This rule accepts an options object with the following property:

- `ignores` (`string[]`, default `[]`): Function names matching `use*` that are
  stateless helpers and should be allowed inside callbacks (for example,
  `["useSprite"]`).
