<template>
  <div class="page">
    <el-tabs v-model="tab">
      <!-- ========= 下发目标 ========= -->
      <el-tab-pane label="下发目标" name="targets">
        <div class="page-header">
          <div class="ph-row">
            <div>
              <div class="ph-title">下发目标</div>
              <div class="ph-desc">配置下游推理平台的接收地址</div>
            </div>
            <div class="ph-actions">
              <el-button type="primary" :icon="Plus" @click="openCreate">新建目标</el-button>
            </div>
          </div>
        </div>

        <div class="content-card" v-loading="loading">
          <div class="cc-body">
            <el-table :data="targets" stripe>
              <el-table-column prop="id" label="ID" width="60" />
              <el-table-column prop="name" label="名称" width="160">
                <template #default="{ row }">
                  <span style="font-weight:600">{{ row.name }}</span>
                </template>
              </el-table-column>
              <el-table-column prop="base_url" label="Base URL" min-width="200" show-overflow-tooltip />
              <el-table-column prop="push_path" label="接收路径" width="180" />
              <el-table-column prop="push_mode" label="模式" width="80">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.push_mode === 'url' ? 'success' : 'warning'" effect="light">{{ row.push_mode }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="auth_type" label="鉴权" width="100" />
              <el-table-column label="启用" width="70">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.enabled ? 'success' : 'info'" effect="plain">{{ row.enabled ? '✓' : '×' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="220" fixed="right">
                <template #default="{ row }">
                  <el-button size="small" @click="testTarget(row)">连通测试</el-button>
                  <el-button size="small" :icon="Edit" @click="openEdit(row)">编辑</el-button>
                  <el-button size="small" type="danger" :icon="Delete" @click="delTarget(row)" />
                </template>
              </el-table-column>
            </el-table>
          </div>
          <div v-if="!targets.length && !loading" class="empty-state">
            <div class="es-icon"><el-icon size="28"><Connection /></el-icon></div>
            <div class="es-text">还没有下发目标<br />新建一个下游推理平台接收地址</div>
          </div>
        </div>

        <el-dialog v-model="dlg" :title="form.id ? '编辑目标' : '新建目标'" width="600px" @close="resetForm">
          <el-form :model="form" label-width="100px">
            <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
            <el-form-item label="说明"><el-input v-model="form.description" /></el-form-item>
            <el-form-item label="Base URL">
              <el-input v-model="form.base_url" placeholder="https://infer.mycorp.com" />
            </el-form-item>
            <el-form-item label="接收路径">
              <el-input v-model="form.push_path" placeholder="/api/models/receive" />
            </el-form-item>
            <el-form-item label="推送模式">
              <el-radio-group v-model="form.push_mode">
                <el-radio value="url">URL（下游来拉，推荐）</el-radio>
                <el-radio value="file">FILE（直接 POST 文件）</el-radio>
              </el-radio-group>
            </el-form-item>
            <el-form-item label="鉴权方式">
              <el-select v-model="form.auth_type" style="width:140px">
                <el-option label="无" value="none" />
                <el-option label="Bearer Token" value="bearer" />
                <el-option label="API Key" value="api_key" />
                <el-option label="Basic" value="basic" />
              </el-select>
            </el-form-item>
            <el-form-item label="鉴权值" v-if="form.auth_type !== 'none'">
              <el-input v-model="form.auth_value" :placeholder="authPh" />
            </el-form-item>
            <el-form-item label="额外 Headers">
              <el-input v-model="headersStr" type="textarea" rows="2" placeholder='{"X-Foo":"bar"}' />
            </el-form-item>
            <el-form-item label="启用">
              <el-switch v-model="form.enabled" :active-value="1" :inactive-value="0" />
            </el-form-item>
          </el-form>
          <template #footer>
            <el-button @click="dlg = false">取消</el-button>
            <el-button type="primary" :loading="saving" @click="save">保存</el-button>
          </template>
        </el-dialog>
      </el-tab-pane>

      <!-- ========= 下发记录 ========= -->
      <el-tab-pane label="下发记录" name="history">
        <div class="page-header">
          <div class="ph-row">
            <div>
              <div class="ph-title">下发记录</div>
              <div class="ph-desc">最近的模型推送记录与结果</div>
            </div>
            <div class="ph-actions">
              <el-button :icon="Refresh" @click="loadHistory">刷新</el-button>
            </div>
          </div>
        </div>
        <div class="content-card">
          <div class="cc-body">
            <el-table :data="history" stripe>
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column prop="model_id" label="模型 ID" width="80" />
          <el-table-column label="目标" width="160">
            <template #default="{ row }">{{ targetName(row.target_id) }}</template>
          </el-table-column>
          <el-table-column prop="status" label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="statusColor(row.status)">{{ row.status }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="http_status" label="HTTP" width="80" />
          <el-table-column prop="error_msg" label="错误" />
          <el-table-column prop="created_at" label="时间" width="170">
            <template #default="{ row }">{{ fmt(row.created_at) }}</template>
          </el-table-column>
          <el-table-column label="详情" width="80">
            <template #default="{ row }">
              <el-button link size="small" @click="showDetail(row)">查看</el-button>
            </template>
          </el-table-column>
            </el-table>
          </div>
        </div>

        <el-drawer v-model="detailDlg" title="下发详情" size="500px">
          <pre class="code-block">{{ JSON.stringify(detail, null, 2) }}</pre>
        </el-drawer>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import dayjs from 'dayjs'
import { DistributionApi } from '@/api'

const tab = ref('targets')
const targets = ref([]); const history = ref([]); const loading = ref(false)
const dlg = ref(false); const saving = ref(false); const headersStr = ref('{}')
const form = ref(empty())
const detailDlg = ref(false); const detail = ref({})

const fmt = (s) => dayjs(s).format('MM-DD HH:mm:ss')
const statusColor = (s) => ({ pending:'info', success:'success', failed:'danger' }[s] || '')
const targetName = (tid) => targets.value.find(t => t.id === tid)?.name || `#${tid}`
const authPh = computed(() => ({
  bearer: 'eyJhbGc...', api_key: 'sk-xxx', basic: 'user:password',
}[form.value.auth_type] || ''))

function empty() {
  return { id:null, name:'', description:'', base_url:'', push_path:'/api/models/receive',
           auth_type:'none', auth_value:'', extra_headers:{}, push_mode:'url', enabled:1 }
}
function resetForm() { form.value = empty(); headersStr.value = '{}' }

async function load() {
  loading.value = true
  try { targets.value = (await DistributionApi.listTargets()).data } finally { loading.value = false }
}
async function loadHistory() {
  history.value = (await DistributionApi.history({ limit: 100 })).data
}

function openCreate() { resetForm(); dlg.value = true }
function openEdit(row) {
  form.value = JSON.parse(JSON.stringify(row))
  headersStr.value = JSON.stringify(row.extra_headers || {}, null, 2)
  dlg.value = true
}
async function save() {
  try { form.value.extra_headers = JSON.parse(headersStr.value || '{}') }
  catch { return ElMessage.warning('extra_headers 不是合法 JSON') }
  if (!form.value.name || !form.value.base_url) return ElMessage.warning('请填名称和 Base URL')
  saving.value = true
  try {
    const body = { ...form.value }; delete body.id; delete body.created_at
    if (form.value.id) await DistributionApi.updateTarget(form.value.id, body)
    else await DistributionApi.createTarget(body)
    ElMessage.success('已保存'); dlg.value = false; await load()
  } finally { saving.value = false }
}
async function delTarget(row) {
  await ElMessageBox.confirm(`删除 ${row.name}？`, '确认', { type: 'warning' })
  await DistributionApi.removeTarget(row.id); await load()
}
async function testTarget(row) {
  const r = await DistributionApi.testTarget(row.id)
  if (r.code === 200) ElMessage.success(`✓ HTTP ${r.data.http}`)
}
function showDetail(row) { detail.value = row; detailDlg.value = true }

watch(tab, (v) => { if (v === 'history') loadHistory() })
onMounted(load)
</script>

