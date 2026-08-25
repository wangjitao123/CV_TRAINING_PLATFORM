<template>
  <div class="page" style="height:calc(100vh - 80px);display:flex;flex-direction:column">
    <div class="toolbar">
      <div>
        <el-button :icon="Back" link @click="$router.back()">返回</el-button>
        <span class="page-title" style="margin-left:8px">
          <el-icon><EditPen /></el-icon>
          标注 — Project #{{ pid }}
        </span>
        <el-tag style="margin-left:10px" v-if="lsUrl" type="success">已对接 Label Studio</el-tag>
      </div>
      <div>
        <el-button :icon="Refresh" @click="reload">重新载入</el-button>
        <el-button type="primary" :icon="Download" :loading="syncing" @click="sync">同步标注回平台</el-button>
        <el-link type="primary" :href="lsUrl" target="_blank" style="margin-left:8px">在新窗口打开</el-link>
      </div>
    </div>

    <div v-if="!lsUrl" style="flex:1;display:flex;align-items:center;justify-content:center;color:var(--text-secondary)">
      该项目尚未关联 Label Studio。请先在「项目管理」里创建时确保已配置 LS_API_TOKEN，
      <br>或手工在 Label Studio 里创建项目后把 ls_project_id 填进 DB。
    </div>

    <iframe v-else :src="lsUrl" style="flex:1;width:100%;border:none;background:var(--bg-card)" />
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Back, Refresh, Download, EditPen } from '@element-plus/icons-vue'
import { ProjectApi, AnnotationApi } from '@/api'

const route = useRoute()
const pid = computed(() => Number(route.params.projectId))
const lsUrl = ref('')
const syncing = ref(false)

async function reload() {
  try {
    const r = await ProjectApi.lsUrl(pid.value)
    lsUrl.value = r.data.url + '?t=' + Date.now()
  } catch { lsUrl.value = '' }
}
async function sync() {
  syncing.value = true
  try {
    const r = await AnnotationApi.syncFromLS(pid.value)
    ElMessage.success(`同步 ${r.data.synced} 条标注`)
  } finally { syncing.value = false }
}
onMounted(reload)
</script>

