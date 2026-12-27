import * as tseslint from "typescript-eslint"
import unicornPlugin from "eslint-plugin-unicorn"
import playwrightPlugin from "eslint-plugin-playwright"
import vitestPlugin from "@vitest/eslint-plugin"
import { configs as jsoncConfigs } from "eslint-plugin-jsonc"
import eslintCommentsConfigs from "@eslint-community/eslint-plugin-eslint-comments/configs"
import prettierConfig from "eslint-config-prettier"
import globals from "globals"

import typescriptConfig from "./configs/typescript"
import importConfig from "./configs/import"
import vueConfig from "./configs/vue"
import rules from "./rules"

const plugin = {
  configs: {},
  meta: { name: "@openverse", version: "0.0.0" },
  rules: {
    "analytics-configuration": rules["analytics-configuration"],
    "no-composable-in-callback": rules["no-composable-in-callback"],
    "no-unexplained-disabled-test": rules["no-unexplained-disabled-test"],
    "translation-strings": rules["translation-strings"],
    "key-name-casing": rules["key-name-casing"],
  },
}

Object.assign(plugin.configs, {
  project: tseslint.config(
    {
      name: "openverse:common-config",
      plugins: {
        "@openverse": plugin,
        unicorn: unicornPlugin,
        playwright: playwrightPlugin,
      },
      extends: [
        eslintCommentsConfigs.recommended,
        ...typescriptConfig,
        ...importConfig,
        ...jsoncConfigs["flat/recommended-with-jsonc"],
        vitestPlugin.configs.recommended,
      ],
      languageOptions: {
        ecmaVersion: 2022,
        globals: {
          ...globals.node,
          ...globals.browser,
        },
      },
      rules: {
        "@openverse/analytics-configuration": [
          "error",
          {
            reservedPropNames: ["width", "height"],
          },
        ],
        "@openverse/no-composable-in-callback": [
          "error",
          {
            // Stateless SVG sprite path helper, not a reactive Vue composable.
            ignores: ["useSprite"],
          },
        ],
        "@openverse/no-unexplained-disabled-test": ["error"],
        "@openverse/translation-strings": ["error"],
        "no-console": "off",
        "unicorn/filename-case": [
          "error",
          { case: "kebabCase", checkDirectories: false },
        ],
        "unicorn/switch-case-braces": ["error"],
        curly: ["error", "all"],
      },
    },
    {
      // eslint-plugin-jsonc lints these with the `jsonc/x` language, which
      // JS-only rules reject in ESLint 10.
      name: "openverse:jsonc-language",
      files: ["**/*.json", "**/*.json5", "**/*.jsonc"],
      rules: {
        "unicorn/switch-case-braces": "off",
      },
    },

    {
      name: "openverse:vue-config",
      extends: [...vueConfig],
    },
    prettierConfig,

    {
      name: "openverse:test:packages-unit-tests",
      settings: {
        vitest: {
          typecheck: true,
        },
      },
      languageOptions: {
        globals: {
          ...vitestPlugin.environments.env.globals,
        },
      },
      files: ["packages/js/**/*/test/**"],
      extends: [vitestPlugin.configs.recommended],
      rules: {
        // Superseded by `@openverse/no-unexplained-disabled-test`
        "vitest/no-disabled-test": "off",
      },
    },
    {
      name: "openverse:test:frontend-unit-tests",
      languageOptions: {
        globals: {
          ...globals.browser,
          ...vitestPlugin.environments.env.globals,
        },
      },
      files: ["frontend/test/unit/**"],
      extends: [vitestPlugin.configs.recommended],
      rules: {
        "vitest/consistent-test-filename": [
          "error",
          { pattern: ".*\\.spec\\.(ts|js)$" },
        ],
        "vitest/no-focused-tests": ["error"],
        "vitest/no-conditional-expect": ["error"],
        "import-x/no-named-as-default-member": ["off"],
        "@intlify/vue-i18n/no-raw-text": ["off"],
        // Superseded by `@openverse/no-unexplained-disabled-test`
        "vitest/no-disabled-test": ["off"],
        "no-restricted-imports": [
          "error",
          {
            name: "pinia",
            message:
              "Please import pinia test utils from `~~/test/unit/test-utils/pinia`. The test-utils version ensures proper setup of universally necessary Nuxt context mocks.",
          },
        ],
        "no-restricted-syntax": [
          "error",
          {
            selector:
              "ImportDeclaration[source.value='@vue/test-utils']:has(ImportSpecifier[local.name='shallowMount'])",
            message:
              "Do not use @vue/test-utils' `shallowMount`. Use `~~/test/unit/test-utils/render` instead which includes helpful context setup or @testing-library/vue's `render` directly.",
          },
        ],
      },
    },

    {
      name: "openverse:test:playwright",
      files: ["frontend/test/{playwright,storybook}/**"],
      rules: {
        ...playwrightPlugin.configs["flat/recommended"].rules,
        // Superseded by `@openverse/no-unexplained-disabled-test`
        "playwright/no-skipped-test": "off",

        // The following duplicate TypeScript functionality. All our Playwright tests are in TypeScript and type checks will already catch non-string titles.
        "playwright/valid-title": "off",
        "playwright/valid-describe-callback": "off",

        "playwright/expect-expect": [
          "error",
          {
            assertFunctionNames: [
              // Shared assertion for confirming sent events
              "expectEventPayloadToMatch",
              // Shared assertion for visual regression tests
              "expectSnapshot",
              "expectScreenshotAreaSnapshot",
              // Shared assertion for checkbox state
              "expectCheckboxState",
            ],
          },
        ],

        "no-restricted-imports": [
          "error",
          {
            name: "@playwright/test",
            importNames: ["test"],
            message:
              "Import test from `~~/test/playwright/utils/test` to ensure global fixtures are used.",
          },
        ],
      },
    },
    {
      name: "openverse:case:filenames",
      files: [
        "automations/js/src/**",
        "frontend/test/**",
        "frontend/src/**/**.json",
      ],
      rules: {
        "unicorn/filename-case": "off",
      },
    },
    {
      name: "openverse:case:components-filenames",
      files: ["frontend/src/components/**"],
      rules: {
        "unicorn/filename-case": [
          "error",
          // Allow things like `Component.stories.js` and `Component.types.js`
          {
            case: "pascalCase",
            checkDirectories: false,
            ignore: [".eslintrc.js", ".*\\..*\\.js", ".*\\.json"],
          },
        ],
      },
    }
  ),
})

export default plugin
