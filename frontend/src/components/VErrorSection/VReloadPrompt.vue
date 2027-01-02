<script setup lang="ts">
import VButton from "~/components/VButton.vue"

const reload = () => window.location.reload()
</script>

<template>
  <div class="flex flex-col items-center gap-4">
    <p class="text-center label-regular md:heading-6">
      {{ $t("challenged.description") }}
    </p>
    <VButton variant="filled-dark" size="medium" @click="reload">
      {{ $t("challenged.reload") }}
    </VButton>
  </div>
</template>
