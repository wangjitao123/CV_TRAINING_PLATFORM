<template>
  <div class="page">
    <div class="page-header">
      <div class="ph-row">
        <div>
          <div class="ph-title">
            <el-icon><Box /></el-icon>
            业务插件
          </div>
          <div class="ph-desc">后端插件化检测逻辑，可被摄像头实例引用</div>
        </div>
        <div class="ph-actions">
          <el-tag type="info" size="small" effect="light" round>共 {{ rows.length }} 个已注册</el-tag>
        </div>
      </div>
    </div>

    <el-row :gutter="14">
      <el-col :xs="24" :sm="12" :md="8" v-for="p in rows" :key="p.name" style="margin-bottom:14px">
        <div class="plugin-card">
          <div class="pc-head">
            <div class="pc-icon">
              <el-icon size="16"><Box /></el-icon>
            </div>
            <span class="pc-name">{{ p.name }}</span>
            <el-tag size="small" :type="p.requires_tracking ? 'warning' : 'info'" effect="light">
              {{ p.requires_tracking ? '需跟踪' : '仅检测' }}
            </el-tag>
          </div>
          <div class="pc-desc">{{ p.description }}</div>
          <div class="pc-divider"></div>
          <div class="pc-config-label">配置项 ({{ (p.config_schema?.fields || []).length }})</div>
          <div class="pc-config-list">
            <div v-for="f in (p.config_schema?.fields || [])" :key="f.key" class="pc-config-item">
              <code>{{ f.key }}</code>
              <span class="muted">{{ f.label }}</span>
              <el-tag size="small" type="info" effect="plain">{{ f.type }}</el-tag>
            </div>
          </div>
        </div>
      </el-col>
    </el-row>

    <div v-if="!rows.length" class="empty-state">
      <div class="es-icon"><el-icon size="28"><Box /></el-icon></div>
      <div class="es-text">未发现插件，请检查 backend/app/plugins 目录</div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { Box } from '@element-plus/icons-vue'
import { PluginApi } from '@/api'

const rows = ref([])
onMounted(async () => { rows.value = (await PluginApi.list()).data })
</script>

<style scoped>
.plugin-card {
  background: var(--bg-card);
  border: 1px solid var(--border-color-light);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  padding: 16px 18px;
  transition: box-shadow .2s, transform .2s;
  height: 100%;
}
.plugin-card:hover { box-shadow: var(--shadow-md); transform: translateY(-2px); }
.pc-head { display: flex; align-items: center; gap: 8px; }
.pc-icon {
  width: 28px; height: 28px; border-radius: 8px;
  background: linear-gradient(135deg, var(--brand-100), var(--brand-200));
  color: var(--brand-500);
  display: flex; align-items: center; justify-content: center;
}
.pc-name { font-weight: 600; font-size: 15px; color: var(--text-primary); }
.pc-desc {
  font-size: 13px; color: var(--text-secondary);
  margin-top: 10px; min-height: 40px; line-height: 1.6;
}
.pc-divider { height: 1px; background: var(--border-color-light); margin: 12px 0; }
.pc-config-label { font-size: 12px; color: var(--text-secondary); margin-bottom: 8px; }
.pc-config-list { display: flex; flex-direction: column; gap: 6px; }
.pc-config-item {
  display: flex; align-items: center; gap: 8px;
  font-size: 12px; color: var(--text-regular);
}
.pc-config-item code {
  background: var(--bg-subtle); padding: 1px 6px;
  border-radius: 4px; font-size: 11px;
  color: var(--brand-600);
}
</style>

