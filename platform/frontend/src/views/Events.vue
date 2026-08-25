<template>
  <div class="page">
    <div class="page-header">
      <div class="ph-row">
        <div>
          <div class="ph-title">
            <el-icon><List /></el-icon>
            事件流
          </div>
          <div class="ph-desc">系统内任务/接口产生的事件记录，5 秒自动刷新</div>
        </div>
        <div class="ph-actions">
          <el-button :icon="Refresh" @click="loadEvents">刷新</el-button>
        </div>
      </div>
    </div>

    <el-row :gutter="14">
      <el-col :span="14">
        <div class="content-card">
          <div class="cc-body">
            <el-table :data="events" stripe size="small" max-height="600">
              <el-table-column prop="id" label="ID" width="60" />
              <el-table-column prop="type" label="类型" width="200">
                <template #default="{ row }">
                  <el-tag type="info" effect="plain" size="small">{{ row.type }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="ref_id" label="ref" width="60" />
              <el-table-column label="payload" show-overflow-tooltip>
                <template #default="{ row }">
                  <code style="font-size:12px;color:var(--text-secondary)">{{ JSON.stringify(row.payload) }}</code>
                </template>
              </el-table-column>
              <el-table-column prop="created_at" label="时间" width="160">
                <template #default="{ row }">
                  <span class="muted">{{ fmt(row.created_at) }}</span>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </div>
      </el-col>

      <el-col :span="10">
        <div class="content-card" style="margin-bottom:14px">
          <div class="cc-header">
            <span class="cc-title">
              <el-icon><Search /></el-icon>
              查询 Celery 任务
            </span>
          </div>
          <div class="cc-body" style="padding:16px">
            <el-input v-model="taskId" placeholder="输入 task_id">
              <template #append><el-button :icon="Search" @click="queryTask">查询</el-button></template>
            </el-input>
            <pre v-if="taskInfo" class="code-block" style="margin-top:12px">{{ JSON.stringify(taskInfo, null, 2) }}</pre>
          </div>
        </div>

        <div class="panel">
          <div style="display:flex;align-items:center;gap:6px;margin-bottom:10px">
            <el-icon color="var(--brand-500)"><InfoFilled /></el-icon>
            <span style="font-weight:600;font-size:14px">使用提示</span>
          </div>
          <ul class="muted" style="padding-left:18px;line-height:1.9;font-size:13px">
            <li>事件流由后端任务/接口写入，5 秒自动刷新</li>
            <li>可通过 task_id 查看 Celery 异步任务实时状态</li>
            <li>WebSocket 实时推送将在 Phase 3 加入</li>
          </ul>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { Refresh, List, Search, InfoFilled } from '@element-plus/icons-vue'
import dayjs from 'dayjs'
import { SystemApi } from '@/api'

const events = ref([]); const taskId = ref(''); const taskInfo = ref(null)
const fmt = (s) => dayjs(s).format('MM-DD HH:mm:ss')

async function loadEvents() { events.value = (await SystemApi.events(50)).data }
async function queryTask() {
  if (!taskId.value) return
  taskInfo.value = (await SystemApi.task(taskId.value)).data
}

let timer
onMounted(() => { loadEvents(); timer = setInterval(loadEvents, 5000) })
onUnmounted(() => clearInterval(timer))
</script>

