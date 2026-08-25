<template>
  <div class="page">
    <div class="page-header">
      <div class="ph-row">
        <div>
          <div class="ph-title">
            <el-icon><Files /></el-icon>
            数据集
          </div>
          <div class="ph-desc">管理训练用图片数据集，支持上传/抽帧/增强/预标</div>
        </div>
        <div class="ph-actions">
          <el-select v-model="filterPid" clearable placeholder="按项目筛选" size="default"
            style="width:200px" @change="load">
            <el-option v-for="p in projects" :key="p.id" :label="p.name" :value="p.id" />
          </el-select>
          <el-button type="primary" :icon="Plus" @click="dlg = true">新建数据集</el-button>
        </div>
      </div>
    </div>

    <div class="content-card" v-loading="loading">
      <div class="cc-body">
        <el-table :data="rows" stripe>
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column prop="name" label="名称" min-width="140">
            <template #default="{ row }">
              <span style="font-weight:600;color:var(--text-primary)">{{ row.name }}</span>
            </template>
          </el-table-column>
          <el-table-column label="所属项目" width="160">
            <template #default="{ row }">
              <span class="muted">{{ projectName(row.project_id) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="image_count" label="图片数" width="100">
            <template #default="{ row }">
              <el-tag type="info" effect="plain" round>{{ row.image_count || 0 }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="status" label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="row.status === 'ready' ? 'success' : 'info'" effect="light" size="small">{{ row.status || '—' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="180" fixed="right">
            <template #default="{ row }">
              <el-button size="small" type="primary" :icon="ArrowRight" @click="goDetail(row)">进入</el-button>
              <el-button size="small" type="danger" :icon="Delete" @click="del(row)" />
            </template>
          </el-table-column>
        </el-table>
      </div>
      <div v-if="!rows.length && !loading" class="empty-state">
        <div class="es-icon"><el-icon size="28"><Files /></el-icon></div>
        <div class="es-text">还没有数据集<br />创建项目后即可新建数据集</div>
      </div>
    </div>

    <el-dialog v-model="dlg" title="新建数据集" width="480px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="项目">
          <el-select v-model="form.project_id">
            <el-option v-for="p in projects" :key="p.id" :label="p.name" :value="p.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="form.description" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { Plus, Files, ArrowRight, Delete } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ProjectApi, DatasetApi } from '@/api'

const router = useRouter(); const route = useRoute()
const projects = ref([]); const rows = ref([])
const filterPid = ref(route.query.project_id ? Number(route.query.project_id) : null)
const loading = ref(false); const saving = ref(false); const dlg = ref(false)
const form = ref({ project_id: null, name: '', description: '' })

const projectName = (id) => projects.value.find(p => p.id === id)?.name || `#${id}`

async function load() {
  loading.value = true
  try { rows.value = (await DatasetApi.list(filterPid.value || undefined)).data }
  finally { loading.value = false }
}
async function save() {
  if (!form.value.project_id || !form.value.name) return ElMessage.warning('请填完整')
  saving.value = true
  try { await DatasetApi.create(form.value); ElMessage.success('已创建'); dlg.value = false; await load() }
  finally { saving.value = false }
}
async function del(row) {
  await ElMessageBox.confirm(`删除数据集 [${row.name}]？`, '确认', { type: 'warning' })
  await DatasetApi.remove(row.id); ElMessage.success('已删除'); await load()
}
function goDetail(row) { router.push({ name: 'dataset-detail', params: { id: row.id } }) }

onMounted(async () => {
  projects.value = (await ProjectApi.list()).data
  if (filterPid.value) form.value.project_id = filterPid.value
  await load()
})
</script>

