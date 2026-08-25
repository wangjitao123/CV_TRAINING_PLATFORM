<template>
  <div class="page">
    <div class="page-header">
      <div class="ph-row">
        <div>
          <div class="ph-title">
            <el-icon><VideoCamera /></el-icon>
            摄像头 / 业务实例
          </div>
          <div class="ph-desc">管理 RTSP 摄像头，关联插件与模型，实时预览</div>
        </div>
        <div class="ph-actions">
          <el-select v-model="filterPid" clearable placeholder="按项目筛选" size="default"
            style="width:180px" @change="load">
            <el-option v-for="p in projects" :key="p.id" :label="p.name" :value="p.id" />
          </el-select>
          <el-button type="primary" :icon="Plus" @click="openCreate">新建摄像头</el-button>
        </div>
      </div>
    </div>

    <!-- 实时预览墙 -->
    <el-row :gutter="14">
      <el-col :xs="24" :sm="12" :md="8" v-for="cam in rows" :key="cam.id" style="margin-bottom:14px">
        <div class="cam-card">
          <div class="cam-head">
            <div class="cam-name-row">
              <span class="cam-dot" :class="cam.status"></span>
              <span class="cam-name">{{ cam.name }}</span>
              <el-tag size="small" :type="statusColor(cam.status)" effect="light">{{ cam.status }}</el-tag>
            </div>
            <div class="cam-actions">
              <el-button v-if="!cam.enabled" size="small" type="success" :icon="VideoPlay" @click="start(cam)">启动</el-button>
              <el-button v-else size="small" type="warning" :icon="VideoPause" @click="stop(cam)">停止</el-button>
              <el-dropdown trigger="click" @command="(c) => onAction(c, cam)">
                <el-button size="small" :icon="More" link />
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item command="edit">编辑</el-dropdown-item>
                    <el-dropdown-item command="calibrate" v-if="needCalibrate(cam)">门线标定</el-dropdown-item>
                    <el-dropdown-item command="delete" divided>删除</el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </div>
          </div>
          <div class="cam-preview">
            <img v-if="cam.enabled && cam.status === 'running'" :src="mjpeg(cam)" />
            <div v-else class="cam-placeholder">
              <el-icon size="36"><VideoCamera /></el-icon>
              <div style="margin-top:8px;font-size:13px">{{ cam.enabled ? cam.status : '未启动' }}</div>
              <div class="muted" v-if="cam.last_error" style="margin-top:4px">{{ cam.last_error }}</div>
            </div>
          </div>
          <div class="cam-foot">
            <span class="muted">插件 <code>{{ cam.plugin_name }}</code></span>
            <span class="muted">已处理 {{ cam.frame_count || 0 }} 帧</span>
          </div>
        </div>
      </el-col>
    </el-row>

    <div v-if="!rows.length" class="empty-state">
      <div class="es-icon"><el-icon size="28"><VideoCamera /></el-icon></div>
      <div class="es-text">还没有摄像头<br />点右上角新建，填写 RTSP 地址并选择插件</div>
    </div>

    <!-- 编辑对话框 -->
    <el-dialog v-model="dlg" :title="form.id ? '编辑摄像头' : '新建摄像头'" width="640px" @close="resetForm">
      <el-form :model="form" label-width="100px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="项目">
          <el-select v-model="form.project_id" clearable>
            <el-option v-for="p in projects" :key="p.id" :label="p.name" :value="p.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="RTSP">
          <el-input v-model="form.rtsp" placeholder="rtsp://user:pwd@host:554/..." />
        </el-form-item>
        <el-form-item label="检测模型">
          <el-select v-model="form.model_id" clearable placeholder="不选则用 yolov8n.pt">
            <el-option v-for="m in models" :key="m.id"
              :label="`${m.name} ${m.version} (${m.arch})`" :value="m.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="业务插件">
          <el-select v-model="form.plugin_name" @change="onPluginChange">
            <el-option v-for="pl in plugins" :key="pl.name" :label="`${pl.name} - ${pl.description}`" :value="pl.name" />
          </el-select>
        </el-form-item>

        <!-- 动态生成插件配置表单 -->
        <template v-if="currentPlugin">
          <el-divider>插件配置</el-divider>
          <el-form-item v-for="f in currentPlugin.config_schema.fields" :key="f.key" :label="f.label">
            <el-input-number v-if="f.type === 'number'" v-model="form.plugin_config[f.key]" />
            <el-select v-else-if="f.type === 'select'" v-model="form.plugin_config[f.key]">
              <el-option v-for="o in f.options" :key="o" :label="o" :value="o" />
            </el-select>
            <div v-else-if="f.type === 'line'">
              <el-input v-model="lineStr[f.key]" placeholder="例：200,400 1080,400" />
              <div class="muted">两点用空格分隔，每点的 x,y 用逗号分隔。也可启动后用「门线标定」</div>
            </div>
            <el-input v-else-if="f.type === 'json'" type="textarea" rows="3"
                       v-model="jsonStr[f.key]" placeholder='例：{"0":"未戴安全帽"}' />
            <el-input v-else v-model="form.plugin_config[f.key]" />
          </el-form-item>
        </template>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <!-- 门线标定 -->
    <el-dialog v-model="calDlg" title="门线标定" width="900px">
      <div v-if="calCam">
        <div class="muted" style="margin-bottom:8px">在画面上点击 2 个点作为门线</div>
        <div class="stage">
          <img ref="snapImg" :src="snap" @load="onSnapLoad" />
          <canvas ref="overlay" @click="onCanvasClick" />
        </div>
        <div style="margin-top:10px">
          <el-radio-group v-model="calDir">
            <el-radio-button v-for="d in ['up','down','left','right']" :key="d" :value="d">{{ d }}</el-radio-button>
          </el-radio-group>
          &nbsp;&nbsp;
          <span class="muted">点：{{ calPts }} | 逆行方向：{{ calDir }}</span>
        </div>
      </div>
      <template #footer>
        <el-button @click="calPts = []">清除点</el-button>
        <el-button type="primary" :disabled="calPts.length !== 2" @click="saveCal">保存标定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onUnmounted, computed, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, More, VideoPlay, VideoPause, VideoCamera } from '@element-plus/icons-vue'
import { CameraApi, PluginApi, ProjectApi, ModelApi } from '@/api'

const rows = ref([])
const projects = ref([]); const plugins = ref([]); const models = ref([])
const filterPid = ref(null)

const dlg = ref(false); const saving = ref(false)
const form = reactive({
  id: null, name: '', project_id: null, rtsp: '',
  model_id: null, plugin_name: '', plugin_config: {}, enabled: 0,
})
const lineStr = reactive({})
const jsonStr = reactive({})

const currentPlugin = computed(() => plugins.value.find(p => p.name === form.plugin_name))

const statusColor = (s) => ({ running:'success', stopped:'info', connecting:'warning', error:'danger' }[s] || 'info')
const needCalibrate = (cam) => cam.plugin_name === 'reverse_gate'
const mjpeg = (cam) => CameraApi.mjpegUrl(cam.id)

async function load() {
  rows.value = (await CameraApi.list(filterPid.value || undefined)).data
}
async function loadMeta() {
  projects.value = (await ProjectApi.list()).data
  plugins.value = (await PluginApi.list()).data
  models.value = (await ModelApi.list()).data
}

function resetForm() {
  Object.assign(form, { id: null, name: '', project_id: null, rtsp: '',
    model_id: null, plugin_name: '', plugin_config: {}, enabled: 0 })
  Object.keys(lineStr).forEach(k => delete lineStr[k])
  Object.keys(jsonStr).forEach(k => delete jsonStr[k])
}

function openCreate() {
  resetForm()
  if (plugins.value.length) form.plugin_name = plugins.value[0].name
  onPluginChange(form.plugin_name)
  dlg.value = true
}

function onPluginChange(name) {
  form.plugin_config = {}
  const p = plugins.value.find(x => x.name === name)
  if (!p) return
  // 套默认值
  for (const f of p.config_schema.fields || []) {
    form.plugin_config[f.key] = JSON.parse(JSON.stringify(f.default ?? null))
    if (f.type === 'line') {
      const v = form.plugin_config[f.key] || [[0,0],[0,0]]
      lineStr[f.key] = `${v[0][0]},${v[0][1]} ${v[1][0]},${v[1][1]}`
    } else if (f.type === 'json') {
      jsonStr[f.key] = JSON.stringify(form.plugin_config[f.key] || {})
    }
  }
}

function onAction(cmd, cam) {
  if (cmd === 'edit') openEdit(cam)
  else if (cmd === 'delete') del(cam)
  else if (cmd === 'calibrate') openCal(cam)
}

function openEdit(cam) {
  resetForm()
  Object.assign(form, JSON.parse(JSON.stringify(cam)))
  form.plugin_config = form.plugin_config || {}
  // 把 line/json 字段反向回填字符串
  const p = plugins.value.find(x => x.name === form.plugin_name)
  for (const f of (p?.config_schema?.fields || [])) {
    if (f.type === 'line' && form.plugin_config[f.key]) {
      const v = form.plugin_config[f.key]
      lineStr[f.key] = `${v[0][0]},${v[0][1]} ${v[1][0]},${v[1][1]}`
    } else if (f.type === 'json') {
      jsonStr[f.key] = JSON.stringify(form.plugin_config[f.key] || {})
    }
  }
  dlg.value = true
}

async function save() {
  // 把 line/json 字符串回写到 plugin_config
  const p = currentPlugin.value
  for (const f of (p?.config_schema?.fields || [])) {
    if (f.type === 'line' && lineStr[f.key]) {
      const m = lineStr[f.key].trim().split(/\s+/).map(s => s.split(',').map(Number))
      if (m.length === 2) form.plugin_config[f.key] = m
    } else if (f.type === 'json' && jsonStr[f.key]) {
      try { form.plugin_config[f.key] = JSON.parse(jsonStr[f.key]) }
      catch { return ElMessage.warning(`字段 ${f.key} 不是合法 JSON`) }
    }
  }
  if (!form.name || !form.rtsp || !form.plugin_name)
    return ElMessage.warning('请填完整')

  saving.value = true
  try {
    const body = { ...form }
    delete body.id; delete body.status; delete body.last_error
    delete body.frame_count; delete body.last_frame_at; delete body.created_at
    delete body.mjpeg_url
    if (form.id) await CameraApi.update(form.id, body)
    else await CameraApi.create(body)
    ElMessage.success('已保存')
    dlg.value = false
    await load()
  } finally { saving.value = false }
}

async function start(cam) { await CameraApi.start(cam.id); ElMessage.success('启动信号已发出'); setTimeout(load, 1500) }
async function stop(cam) { await CameraApi.stop(cam.id); ElMessage.success('停止信号已发出'); setTimeout(load, 1500) }
async function del(cam) {
  await ElMessageBox.confirm(`删除 ${cam.name}？`, '确认', { type: 'warning' })
  await CameraApi.remove(cam.id); await load()
}

// ---------- 标定 ----------
const calDlg = ref(false); const calCam = ref(null); const calPts = ref([])
const calDir = ref('up'); const snap = ref(''); const snapImg = ref(); const overlay = ref()
let natW = 0, natH = 0
function openCal(cam) {
  calCam.value = cam; calPts.value = []; calDir.value = cam.plugin_config?.reverse_dir || 'up'
  snap.value = CameraApi.snapshotUrl(cam.id); calDlg.value = true
}
function onSnapLoad(e) {
  natW = e.target.naturalWidth; natH = e.target.naturalHeight
  nextTick(() => {
    const c = overlay.value
    c.width = natW; c.height = natH
    c.style.width = e.target.width + 'px'
    c.style.height = e.target.height + 'px'
    redraw()
  })
}
function onCanvasClick(e) {
  const r = e.target.getBoundingClientRect()
  const x = Math.round((e.clientX - r.left) / r.width * natW)
  const y = Math.round((e.clientY - r.top) / r.height * natH)
  if (calPts.value.length >= 2) calPts.value = []
  calPts.value.push([x, y]); redraw()
}
function redraw() {
  const c = overlay.value; if (!c) return
  const ctx = c.getContext('2d'); ctx.clearRect(0, 0, c.width, c.height)
  ctx.fillStyle = '#0f0'
  for (const [x, y] of calPts.value) { ctx.beginPath(); ctx.arc(x, y, 8, 0, 6.28); ctx.fill() }
  if (calPts.value.length === 2) {
    ctx.strokeStyle = 'yellow'; ctx.lineWidth = 3
    ctx.beginPath(); ctx.moveTo(...calPts.value[0]); ctx.lineTo(...calPts.value[1]); ctx.stroke()
  }
}
async function saveCal() {
  const cfg = JSON.parse(JSON.stringify(calCam.value.plugin_config || {}))
  cfg.gate_line = calPts.value
  cfg.reverse_dir = calDir.value
  const body = {
    project_id: calCam.value.project_id, name: calCam.value.name, rtsp: calCam.value.rtsp,
    model_id: calCam.value.model_id, plugin_name: calCam.value.plugin_name,
    plugin_config: cfg, enabled: calCam.value.enabled,
  }
  await CameraApi.update(calCam.value.id, body)
  ElMessage.success('已保存，inferencer 自动重载')
  calDlg.value = false; await load()
}

let timer
onMounted(async () => { await loadMeta(); await load(); timer = setInterval(load, 5000) })
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.cam-card {
  background: var(--bg-card);
  border: 1px solid var(--border-color-light);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
  transition: box-shadow .2s, transform .2s;
}
.cam-card:hover { box-shadow: var(--shadow-md); transform: translateY(-1px); }
.cam-head {
  display: flex; justify-content: space-between; align-items: center;
  padding: 10px 14px; border-bottom: 1px solid var(--border-color-light);
}
.cam-name-row { display: flex; align-items: center; gap: 8px; }
.cam-name { font-weight: 600; font-size: 14px; color: var(--text-primary); }
.cam-dot {
  width: 8px; height: 8px; border-radius: 50%;
  background: var(--text-placeholder); flex-shrink: 0;
}
.cam-dot.running { background: var(--color-success); box-shadow: 0 0 6px rgba(16,185,129,.5); }
.cam-dot.connecting { background: var(--color-warning); animation: pulse 1.2s infinite; }
.cam-dot.error { background: var(--color-danger); }
.cam-dot.stopped { background: var(--text-secondary); }
@keyframes pulse { 0%,100% { opacity:1 } 50% { opacity:.4 } }
.cam-actions { display: flex; align-items: center; gap: 4px; }
.cam-preview {
  background: #0a0e17; aspect-ratio: 16/9;
  display: flex; align-items: center; justify-content: center; overflow: hidden;
}
.cam-preview img { width: 100%; height: 100%; object-fit: contain; }
.cam-placeholder { color: var(--text-secondary); text-align: center; }
.cam-foot {
  display: flex; justify-content: space-between; padding: 8px 14px;
  border-top: 1px solid var(--border-color-light);
  background: var(--bg-stripe);
}
.cam-foot code { font-size: 11px; color: var(--brand-500); }
.stage { position: relative; display: inline-block; border: 1px solid var(--border-color); max-width: 100%; border-radius: var(--radius-md); overflow: hidden; }
.stage img { display: block; max-width: 100%; }
.stage canvas { position: absolute; left: 0; top: 0; cursor: crosshair; }
</style>

