<template>
  <div class="page">
    <div class="page-header">
      <div class="ph-row">
        <div>
          <div class="ph-title">
            <el-icon><FolderOpened /></el-icon>
            项目管理
          </div>
          <div class="ph-desc">管理检测/分割/分类任务项目，关联 Label Studio 标注</div>
        </div>
        <div class="ph-actions">
          <el-tag v-if="rows.length" type="info" effect="light" round>共 {{ rows.length }} 个项目</el-tag>
          <el-button type="primary" :icon="Plus" @click="dlg = true">新建项目</el-button>
        </div>
      </div>
    </div>

    <div class="content-card" v-loading="loading">
      <div class="cc-body">
        <el-table :data="rows" stripe>
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column prop="name" label="名称" min-width="120">
            <template #default="{ row }">
              <span style="font-weight:600;color:var(--text-primary)">{{ row.name }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="type" label="类型" width="140">
            <template #default="{ row }">
              <el-tag :type="typeColor(row.type)" effect="light">{{ row.type }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="ls_project_id" label="LS Project" width="110">
            <template #default="{ row }">
              <span v-if="row.ls_project_id">{{ row.ls_project_id }}</span>
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="描述" min-width="160" show-overflow-tooltip />
          <el-table-column prop="created_at" label="创建时间" width="160">
            <template #default="{ row }">
              <span class="muted">{{ fmt(row.created_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="240" fixed="right">
            <template #default="{ row }">
              <el-button size="small" :icon="Folder" @click="goDatasets(row)">数据集</el-button>
              <el-button size="small" type="primary" :icon="EditPen" @click="goAnnotation(row)">标注</el-button>
              <el-button size="small" type="danger" :icon="Delete" @click="del(row)" />
            </template>
          </el-table-column>
        </el-table>
      </div>
      <div v-if="!rows.length && !loading" class="empty-state">
        <div class="es-icon"><el-icon size="28"><FolderOpened /></el-icon></div>
        <div class="es-text">还没有项目<br />点击右上角创建第一个项目</div>
      </div>
    </div>

    <el-dialog v-model="dlg" title="新建项目" width="480px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="类型">
          <el-select v-model="form.type">
            <el-option label="目标检测 detection" value="detection" />
            <el-option label="图像分割 segmentation" value="segmentation" />
            <el-option label="图像分类 classification" value="classification" />
            <el-option label="视频动作识别 video_action" value="video_action" />
          </el-select>
        </el-form-item>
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
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessageBox, ElMessage } from 'element-plus'
import { Plus, FolderOpened, Folder, EditPen, Delete } from '@element-plus/icons-vue'
import dayjs from 'dayjs'
import { ProjectApi } from '@/api'

const router = useRouter()
const rows = ref([])
const loading = ref(false)
const dlg = ref(false)
const saving = ref(false)
const form = ref({ name: '', type: 'detection', description: '' })

const fmt = (s) => dayjs(s).format('YYYY-MM-DD HH:mm')
const typeColor = (t) => ({ detection:'success', segmentation:'primary',
  classification:'warning', video_action:'danger' }[t] || '')

async function load() {
  loading.value = true
  try { rows.value = (await ProjectApi.list()).data } finally { loading.value = false }
}
async function save() {
  if (!form.value.name) return ElMessage.warning('请填名称')
  saving.value = true
  try {
    await ProjectApi.create(form.value)
    ElMessage.success('已创建')
    dlg.value = false
    form.value = { name: '', type: 'detection', description: '' }
    await load()
  } finally { saving.value = false }
}
async function del(row) {
  await ElMessageBox.confirm(`确定删除项目 [${row.name}]？相关数据集会一并删除`, '确认', { type: 'warning' })
  await ProjectApi.remove(row.id); ElMessage.success('已删除'); await load()
}
function goDatasets(row) { router.push({ name: 'datasets', query: { project_id: row.id } }) }
function goAnnotation(row) { router.push({ name: 'annotation', params: { projectId: row.id } }) }
onMounted(load)
</script>

