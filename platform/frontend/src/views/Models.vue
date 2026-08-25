<template>
  <div class="page">
    <div class="page-header">
      <div class="ph-row">
        <div>
          <div class="ph-title">
            <el-icon><MagicStick /></el-icon>
            模型库
          </div>
          <div class="ph-desc">训练产出与导入的模型，支持下载/测试/下发</div>
        </div>
        <div class="ph-actions">
          <el-tag v-if="rows.length" type="info" effect="light" round>共 {{ rows.length }} 个模型</el-tag>
          <el-button :icon="Upload" @click="dlg = true">导入模型</el-button>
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
          <el-table-column prop="version" label="版本" width="80">
            <template #default="{ row }">
              <el-tag type="info" effect="plain" size="small">{{ row.version }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="arch" label="架构" width="110" />
          <el-table-column prop="task_type" label="任务" width="110" />
          <el-table-column prop="status" label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="row.status === 'published' ? 'success' : 'info'" effect="light">{{ row.status }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="created_at" label="创建时间" width="160">
            <template #default="{ row }">
              <span class="muted">{{ fmt(row.created_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="280" fixed="right">
            <template #default="{ row }">
              <el-button size="small" :icon="Download" @click="download(row)">下载</el-button>
              <el-button size="small" type="primary" :icon="Aim" @click="openTest(row)">推断</el-button>
              <el-button size="small" type="success" :icon="Promotion" @click="openPush(row)">下发</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <div v-if="!rows.length && !loading" class="empty-state">
        <div class="es-icon"><el-icon size="28"><MagicStick /></el-icon></div>
        <div class="es-text">模型库为空<br />训练完成后产出会自动入库，也可手动导入</div>
      </div>
    </div>

    <!-- 导入对话框 -->
    <el-dialog v-model="dlg" title="导入外部模型" width="480px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="版本"><el-input v-model="form.version" /></el-form-item>
        <el-form-item label="架构"><el-input v-model="form.arch" /></el-form-item>
        <el-form-item label="任务"><el-input v-model="form.task_type" /></el-form-item>
        <el-form-item label="文件">
          <el-upload :auto-upload="false" :limit="1" :on-change="(f) => file = f.raw"
                     accept=".pt,.onnx">
            <el-button>选择 .pt / .onnx 文件</el-button>
          </el-upload>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="doImport">上传</el-button>
      </template>
    </el-dialog>

    <!-- 测试推断 -->
    <el-dialog v-model="testDlg" :title="`测试推断 - ${currentModel?.name}`" width="640px">
      <el-upload :auto-upload="false" :limit="1" :show-file-list="false"
                  :on-change="(f) => testFile = f.raw">
        <el-button :icon="Upload">选择测试图</el-button>
      </el-upload>
      <el-button type="primary" :loading="predicting" :disabled="!testFile" @click="doPredict" style="margin-left:8px">
        运行推断
      </el-button>
      <div v-if="testFile" style="margin-top:10px">
        <img :src="testUrl" style="max-width:100%;max-height:380px;border-radius:6px" />
      </div>
      <el-table v-if="boxes.length" :data="boxes" size="small" style="margin-top:10px">
        <el-table-column prop="cls" label="cls" width="60" />
        <el-table-column prop="conf" label="conf" width="100">
          <template #default="{ row }">{{ row.conf.toFixed(3) }}</template>
        </el-table-column>
        <el-table-column label="xyxy">
          <template #default="{ row }">{{ row.xyxy.map(x => x.toFixed(0)).join(', ') }}</template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- 推送下游 -->
    <el-dialog v-model="pushDlg" :title="`推送 ${currentModel?.name} 到下游`" width="540px">
      <el-form label-width="100px">
        <el-form-item label="目标平台">
          <el-select v-model="pushTargetId" style="width:100%">
            <el-option v-for="t in targets" :key="t.id"
                       :label="`${t.name} (${t.push_mode}) - ${t.base_url}`" :value="t.id" />
          </el-select>
        </el-form-item>
        <el-alert v-if="pushResult" :type="pushResult.status === 'success' ? 'success' : 'error'"
                  :title="`HTTP ${pushResult.http_status} · ${pushResult.status}`"
                  :description="pushResult.error_msg || (pushResult.response_text || '').slice(0, 300)" show-icon />
      </el-form>
      <template #footer>
        <el-button @click="pushDlg = false">关闭</el-button>
        <el-button type="primary" :loading="pushing" :disabled="!pushTargetId" @click="doPush">立即推送</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import { Upload, MagicStick } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import dayjs from 'dayjs'
import { ModelApi, DistributionApi } from '@/api'

const rows = ref([]); const loading = ref(false)
const dlg = ref(false); const saving = ref(false); const file = ref(null)
const form = ref({ name: '', version: 'v1', arch: 'yolov8n', task_type: 'detection' })

const testDlg = ref(false); const currentModel = ref(null)
const testFile = ref(null); const predicting = ref(false); const boxes = ref([])
const testUrl = computed(() => testFile.value ? URL.createObjectURL(testFile.value) : '')

const pushDlg = ref(false); const pushTargetId = ref(null)
const targets = ref([]); const pushing = ref(false); const pushResult = ref(null)

const fmt = (s) => dayjs(s).format('MM-DD HH:mm')

async function load() {
  loading.value = true
  try { rows.value = (await ModelApi.list()).data } finally { loading.value = false }
}
async function download(row) {
  const r = await ModelApi.downloadUrl(row.id); window.open(r.data.url, '_blank')
}
async function doImport() {
  if (!file.value) return ElMessage.warning('请选择文件')
  saving.value = true
  try { await ModelApi.importModel(form.value, file.value); ElMessage.success('已导入'); dlg.value = false; await load() }
  finally { saving.value = false }
}

function openTest(row) {
  currentModel.value = row; testFile.value = null; boxes.value = []; testDlg.value = true
}
async function doPredict() {
  predicting.value = true
  try {
    const r = await ModelApi.predict(currentModel.value.id, testFile.value, 0.4)
    boxes.value = r.data.boxes || []
    ElMessage.success(`检测到 ${boxes.value.length} 个目标`)
  } finally { predicting.value = false }
}

async function openPush(row) {
  currentModel.value = row; pushTargetId.value = null; pushResult.value = null
  targets.value = (await DistributionApi.listTargets()).data.filter(t => t.enabled)
  if (!targets.value.length) {
    ElMessage.warning('还没有下发目标，请先到「模型分发」页配置')
    return
  }
  pushTargetId.value = targets.value[0].id
  pushDlg.value = true
}
async function doPush() {
  pushing.value = true
  try {
    const r = await DistributionApi.push(currentModel.value.id, pushTargetId.value)
    pushResult.value = r.data
    if (r.data.status === 'success') ElMessage.success('推送成功')
    else ElMessage.error(`${r.data.error_msg || 'HTTP ' + r.data.http_status}`)
  } finally { pushing.value = false }
}

onMounted(load)
</script>

