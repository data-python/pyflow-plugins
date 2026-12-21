<template>
  <textarea
    class="code-preview-editor"
    :value="modelValue"
    :readonly="readOnly"
    :wrap="wordWrap ? 'soft' : 'off'"
    spellcheck="false"
    :aria-label="filePath || '代码预览'"
    @input="$emit('update:modelValue', $event.target.value)"
  ></textarea>
</template>

<script setup>
defineProps({
  modelValue: { type: String, default: '' },
  language: { type: String, default: 'plaintext' },
  filePath: { type: String, default: '' },
  readOnly: { type: Boolean, default: false },
  wordWrap: { type: Boolean, default: false },
})
defineEmits(['update:modelValue'])
</script>

<style scoped>
.code-preview-editor {
  display: block;
  width: 100%;
  height: 100%;
  min-height: 120px;
  padding: 10px 12px;
  box-sizing: border-box;
  resize: none;
  border: 1px solid var(--color-border-2, #e5e6eb);
  border-radius: 4px;
  outline: none;
  background: #1e1e1e;
  color: #d4d4d4;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace;
  font-size: 12px;
  line-height: 1.55;
  tab-size: 2;
}
.code-preview-editor:focus { border-color: rgb(var(--primary-6, 22, 93, 255)); }
</style>