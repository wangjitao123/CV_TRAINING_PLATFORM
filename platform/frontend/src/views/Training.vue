<template>
  <div class="page">
    <div class="page-header">
      <div class="ph-row">
        <div>
          <div class="ph-title">
            <el-icon><Cpu /></el-icon>
            训练任务
          </div>
          <div class="ph-desc">基于 YOLOv8 的模型训练，支持自动超参与产出管理</div>
        </div>
        <div class="ph-actions">
          <el-button :icon="Refresh" @click="load">刷新</el-button>
          <el-button type="primary" :icon="Plus" @click="openDlg">新建训练</el-button>
        </div>
      </div>
    </div>

    <div class="content-card" v-loading="loading">
      <div class="cc-body">
        <el-table :data="rows" stripe>
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column label="项目/数据集" width="160">
            <template #default="{ row }">
              <span class="muted">P{{ row.project_id }} / D{{ row.dataset_id }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="base_model" label="基础模型" width="130" />
          <el-table-column prop="status" label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="statusColor(row.status)" effect="light">{{ row.status }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="进度" width="180">
            <template #default="{ row }">
              <el-progress :percentage="Math.round((row.progress || 0) * 100)"
                           :status="row.status === 'failed' ? 'exception' : ''"
                           :stroke-width="6" />
            </template>
          </el-table-column>
          <el-table-column prop="output_model_id" label="产出模型" width="100">
            <template #default="{ row }">
              <el-tag v-if="row.output_model_id" type="success" effect="plain">#{{ row.output_model_id }}</el-tag>
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column label="超参" min-width="200" show-overflow-tooltip>
            <template #default="{ row }">
              <span class="muted">{{ JSON.stringify(row.hyperparams) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="created_at" label="创建时间" width="160">
            <template #default="{ row }">
              <span class="muted">{{ fmt(row.created_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="100" fixed="right">
            <template #default="{ row }">
              <el-button size="small" :icon="View" @click="showDetail(row)">详情</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <div v-if="!rows.length && !loading" class="empty-state">
        <div class="es-icon"><el-icon size="28"><Cpu /></el-icon></div>
        <div class="es-text">还没有训练任务<br />选择项目和数据集后开始训练</div>
      </div>
    </div>

    <!-- 新建训练 -->
    <el-dialog v-model="dlg" title="新建训练任务" width="680px">
      <el-form :model="form" label-width="110px">
        <el-form-item label="项目">
          <el-select v-model="form.project_id" @change="onPidChange" style="width:100%">
            <el-option v-for="p in projects" :key="p.id" :label="p.name" :value="p.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="数据集">
          <el-select v-model="form.dataset_id" style="width:100%">
            <el-option v-for="d in datasets" :key="d.id" :label="`${d.name} (${d.image_count}张)`" :value="d.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="基础模型"><el-input v-model="form.base_model" /></el-form-item>
        <el-row :gutter="12">
          <el-col :span="8">
            <el-form-item label="epochs">
              <el-input-number v-model="form.epochs" :min="1" :max="500"
                               controls-position="right" style="width:100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="imgsz">
              <el-input-number v-model="form.imgsz" :min="320" :max="2048" :step="32"
                               controls-position="right" style="width:100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="batch">
              <el-input-number v-model="form.batch" :min="1" :max="256"
                               controls-position="right" style="width:100%" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-collapse v-model="advOpen" style="margin-top:4px">
          <el-collapse-item name="adv" title="高级超参（可选，留空使用默认配方）">
            <el-row :gutter="12">
              <el-col :span="8">
                <el-form-item label="lr0 学习率">
                  <el-input-number v-model="form.lr0" :min="0" :max="1" :step="0.0001"
                                   :precision="4" :value-on-clear="null" placeholder="自动"
                                   controls-position="right" style="width:100%" />
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="lrf 末轮衰减">
                  <el-input-number v-model="form.lrf" :min="0" :max="1" :step="0.01"
                                   :precision="3" :value-on-clear="null" placeholder="自动"
                                   controls-position="right" style="width:100%" />
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="optimizer">
                  <el-select v-model="form.optimizer" clearable placeholder="自动" style="width:100%">
                    <el-option label="auto" value="auto" />
                    <el-option label="SGD" value="SGD" />
                    <el-option label="Adam" value="Adam" />
                    <el-option label="AdamW" value="AdamW" />
                    <el-option label="NAdam" value="NAdam" />
                  </el-select>
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="patience 早停">
                  <el-input-number v-model="form.patience" :min="0" :max="200"
                                   :value-on-clear="null" placeholder="自动"
                                   controls-position="right" style="width:100%" />
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="device 设备">
                  <el-input v-model="form.device" placeholder="留空自动选择" />
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="workers 线程">
                  <el-input-number v-model="form.workers" :min="0" :max="32"
                                   :value-on-clear="null" placeholder="自动"
                                   controls-position="right" style="width:100%" />
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="cache 缓存">
                  <el-select v-model="form.cache" clearable placeholder="自动" style="width:100%">
                    <el-option label="False（不缓存）" value="False" />
                    <el-option label="ram（内存）" value="ram" />
                    <el-option label="disk（磁盘）" value="disk" />
                  </el-select>
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="mosaic 马赛克">
                  <el-input-number v-model="form.mosaic" :min="0" :max="1" :step="0.1"
                                   :precision="2" :value-on-clear="null" placeholder="自动"
                                   controls-position="right" style="width:100%" />
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="fliplr 水平翻转">
                  <el-input-number v-model="form.fliplr" :min="0" :max="1" :step="0.1"
                                   :precision="2" :value-on-clear="null" placeholder="自动"
                                   controls-position="right" style="width:100%" />
                </el-form-item>
              </el-col>
            </el-row>
            <el-form-item label="自定义超参">
              <el-input type="textarea" v-model="form.extraText" :rows="3"
                        placeholder="每行一个 键=值，例如：&#10;hsv_h=0.015&#10;mosaic=0.8&#10;save_period=5" />
            </el-form-item>
          </el-collapse-item>
        </el-collapse>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">提交训练</el-button>
      </template>
    </el-dialog>

    <!-- 详情 -->
    <el-drawer v-model="detailDlg" :title="`训练任务 #${detail.id}`" size="500px">
      <div v-if="detail" style="padding:0 8px">
        <div class="detail-list">
          <template v-for="(v, k) in detail" :key="k">
            <div class="dl-key">{{ k }}</div>
            <div class="dl-val">{{ typeof v === 'object' ? JSON.stringify(v) : v }}</div>
          </template>
        </div>
        <el-button type="primary" :icon="Refresh" @click="refreshDetail" style="margin-top:16px">刷新状态</el-button>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { Plus, Refresh, Cpu, View } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import dayjs from 'dayjs'
import { TrainApi, ProjectApi, DatasetApi } from '@/api'

const rows = ref([]); const projects = ref([]); const datasets = ref([])
const loading = ref(false); const saving = ref(false)
const dlg = ref(false); const detailDlg = ref(false); const detail = ref({})
const advOpen = ref([])
const form = ref({
  project_id: null, dataset_id: null, base_model: 'yolov8n.pt', epochs: 50, imgsz: 640, batch: 16,
  lr0: null, lrf: null, optimizer: '', patience: null, device: '',
  workers: null, cache: '', mosaic: null, fliplr: null, extraText: '',
})

const fmt = (s) => dayjs(s).format('MM-DD HH:mm:ss')
const statusColor = (s) => ({ pending:'info', running:'warning', done:'success', failed:'danger' }[s] || '')

async function load() {
  loading.value = true
  try { rows.value = (await TrainApi.list()).data } finally { loading.value = false }
}
async function openDlg() {
  projects.value = (await ProjectApi.list()).data
  dlg.value = true
}
async function onPidChange() {
  datasets.value = (await DatasetApi.list(form.value.project_id)).data
  form.value.dataset_id = null
}
async function submit() {
  if (!form.value.project_id || !form.value.dataset_id) return ElMessage.warning('请选择项目+数据集')
  const body = {
    project_id: form.value.project_id,
    dataset_id: form.value.dataset_id,
    base_model: form.value.base_model || 'yolov8n.pt',
    epochs: form.value.epochs, imgsz: form.value.imgsz, batch: form.value.batch,
    extra_hyp: buildExtraHyp(form.value),
  }
  saving.value = true
  try { await TrainApi.create(body); ElMessage.success('已提交，worker 开始训练'); dlg.value = false; await load() }
  finally { saving.value = false }
}

// 收集高级超参：仅把用户显式填写的字段放进 extra_hyp，空值交给后端默认配方
function buildExtraHyp(f) {
  const hyp = {}
  if (f.lr0 !== null && f.lr0 !== undefined) hyp.lr0 = f.lr0
  if (f.lrf !== null && f.lrf !== undefined) hyp.lrf = f.lrf
  if (f.optimizer) hyp.optimizer = f.optimizer
  if (f.patience !== null && f.patience !== undefined) hyp.patience = f.patience
  if (f.device && String(f.device).trim()) hyp.device = String(f.device).trim()
  if (f.workers !== null && f.workers !== undefined) hyp.workers = f.workers
  if (f.cache) hyp.cache = f.cache === 'False' ? false : f.cache
  if (f.mosaic !== null && f.mosaic !== undefined) hyp.mosaic = f.mosaic
  if (f.fliplr !== null && f.fliplr !== undefined) hyp.fliplr = f.fliplr
  // 解析自定义 KV：每行 键=值，值支持数字 / true / false / 字符串
  ;(f.extraText || '').split(/[\n;]+/).forEach(line => {
    line = line.trim()
    if (!line) return
    const eq = line.indexOf('=')
    if (eq <= 0) return
    const k = line.slice(0, eq).trim()
    const raw = line.slice(eq + 1).trim()
    if (!k) return
    let v = raw
    if (raw === 'true') v = true
    else if (raw === 'false') v = false
    else if (raw !== '' && !Number.isNaN(Number(raw))) v = Number(raw)
    hyp[k] = v
  })
  return hyp
}
async function showDetail(row) { detail.value = (await TrainApi.get(row.id)).data; detailDlg.value = true }
async function refreshDetail() { detail.value = (await TrainApi.get(detail.value.id)).data }

let timer
onMounted(() => { load(); timer = setInterval(load, 5000) })
onUnmounted(() => clearInterval(timer))
</script>

