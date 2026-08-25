<template>
  <div class="page">
    <!-- 欢迎条 -->
    <div class="welcome">
      <div class="welcome-text">
        <div class="welcome-title">欢迎回来 👋</div>
        <div class="welcome-desc">深向视界 CV 训练引擎 · 数据 / 训练 / 推理 一体化平台</div>
      </div>
      <div class="welcome-actions">
        <el-button :icon="Refresh" @click="load">刷新</el-button>
      </div>
    </div>

    <!-- 统计卡片 -->
    <el-row :gutter="14">
      <el-col :xs="12" :sm="8" :md="4" v-for="card in cards" :key="card.k">
        <div class="stat-card">
          <div class="stat-icon" :style="{ background: card.bg }">
            <el-icon size="20"><component :is="card.icon" /></el-icon>
          </div>
          <div class="stat-num" :style="{ color: card.color }">{{ stats[card.k] ?? '-' }}</div>
          <div class="stat-label">{{ card.label }}</div>
        </div>
      </el-col>
    </el-row>

    <el-row :gutter="14" style="margin-top:14px">
      <el-col :xs="24" :md="14">
        <div class="content-card">
          <div class="cc-header">
            <span class="cc-title">
              <el-icon><TrendCharts /></el-icon>
              业务指标
            </span>
            <el-tag type="info" size="small" effect="light">Phase 4 接入</el-tag>
          </div>
          <div class="cc-body">
            <div class="placeholder-block">
              <el-icon size="48" color="#cbd5e1"><DataLine /></el-icon>
              <div style="margin-top:10px">训练曲线 / 各业务报警量 / GPU 利用率 等</div>
            </div>
          </div>
        </div>
      </el-col>

      <el-col :xs="24" :md="10">
        <div class="content-card">
          <div class="cc-header">
            <span class="cc-title">
              <el-icon><BellFilled /></el-icon>
              最新事件
            </span>
            <el-button size="small" link :icon="ArrowRight">全部</el-button>
          </div>
          <div class="cc-body">
            <el-table :data="events" stripe size="small" max-height="280">
              <el-table-column prop="type" label="类型" width="180">
                <template #default="{ row }">
                  <el-tag size="small" effect="plain">{{ row.type }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="ref_id" label="ref" width="60" />
              <el-table-column prop="created_at" label="时间">
                <template #default="{ row }">
                  <span class="muted">{{ fmt(row.created_at) }}</span>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import dayjs from 'dayjs'
import { Refresh, TrendCharts, DataLine, BellFilled, ArrowRight,
  Folder, PictureFilled, Picture, EditPen, MagicStick, Cpu, Files } from '@element-plus/icons-vue'
import { SystemApi } from '@/api'

const stats = ref({})
const events = ref([])
const cards = [
  { k: 'projects',    label: '项目',     color: '#3366ff', bg: 'linear-gradient(135deg,#5b8aff,#3366ff)', icon: Folder },
  { k: 'datasets',    label: '数据集',   color: '#10b981', bg: 'linear-gradient(135deg,#34d399,#10b981)', icon: Files },
  { k: 'images',      label: '图像',     color: '#f59e0b', bg: 'linear-gradient(135deg,#fbbf24,#f59e0b)', icon: PictureFilled },
  { k: 'annotations', label: '标注',     color: '#ef4444', bg: 'linear-gradient(135deg,#f87171,#ef4444)', icon: EditPen },
  { k: 'models',      label: '模型',     color: '#7c5cfc', bg: 'linear-gradient(135deg,#a78bfa,#7c5cfc)', icon: MagicStick },
  { k: 'train_jobs',  label: '训练任务', color: '#0ea5e9', bg: 'linear-gradient(135deg,#38bdf8,#0ea5e9)', icon: Cpu },
]

const fmt = (s) => dayjs(s).format('MM-DD HH:mm:ss')
let timer
async function load() {
  try {
    const s = await SystemApi.stats(); stats.value = s.data
    const e = await SystemApi.events(20); events.value = e.data
  } catch {}
}
onMounted(() => { load(); timer = setInterval(load, 5000) })
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.welcome {
  background: linear-gradient(120deg, #3366ff 0%, #5b8aff 60%, #7c5cfc 100%);
  border-radius: var(--radius-lg);
  padding: 22px 24px;
  color: #fff;
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
  box-shadow: 0 8px 24px rgba(51, 102, 255, .22);
  position: relative;
  overflow: hidden;
}
.welcome::before {
  content: '';
  position: absolute;
  right: -40px; top: -40px;
  width: 200px; height: 200px;
  background: radial-gradient(circle, rgba(255,255,255,.18), transparent 60%);
  border-radius: 50%;
}
.welcome-title { font-size: 20px; font-weight: 700; letter-spacing: 0.5px; }
.welcome-desc  { font-size: 13px; opacity: .88; margin-top: 6px; }
.welcome-actions :deep(.el-button) {
  background: rgba(255,255,255,.16);
  border-color: transparent;
  color: #fff;
}
.welcome-actions :deep(.el-button:hover) { background: rgba(255,255,255,.28); }

.stat-card { min-height: 100px; }
.placeholder-block {
  height: 280px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: var(--text-secondary);
  background: linear-gradient(180deg, var(--bg-subtle), var(--bg-input));
  border-radius: var(--radius-md);
  border: 1px dashed var(--border-color);
}
</style>
