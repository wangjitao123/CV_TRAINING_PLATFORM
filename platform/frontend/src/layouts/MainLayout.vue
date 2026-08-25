<template>
  <el-container style="height:100vh">
    <el-aside :width="collapsed ? '64px' : '226px'" class="sidebar">
      <!-- Logo -->
      <div class="logo" :class="{ collapsed }">
        <div class="logo-icon">
          <el-icon size="22"><View /></el-icon>
        </div>
        <transition name="fade">
          <div v-if="!collapsed" class="logo-text">
            <div class="title">深向视界</div>
            <div class="subtitle"><span class="sub-badge">CV</span> 训练引擎</div>
          </div>
        </transition>
      </div>

      <!-- 菜单（按业务分组） -->
      <el-scrollbar class="menu-scroll">
        <el-menu
          :default-active="$route.path"
          :collapse="collapsed"
          :collapse-transition="false"
          router
          background-color="transparent"
          text-color="#94a3b8"
          active-text-color="#ffffff"
        >
          <template v-for="(group, gi) in groupedRoutes" :key="gi">
            <li class="menu-group-label" v-if="!collapsed && group.label">{{ group.label }}</li>
            <el-menu-item
              v-for="r in group.items"
              :key="r.path"
              :index="'/' + r.path"
              class="side-item"
            >
              <el-icon><component :is="r.meta.icon" /></el-icon>
              <template #title>
                <span>{{ r.meta.title }}</span>
              </template>
            </el-menu-item>
            <li v-if="!collapsed && gi < groupedRoutes.length - 1" class="menu-divider"></li>
          </template>
        </el-menu>
      </el-scrollbar>

      <!-- 侧栏底部 -->
      <div class="sidebar-footer" v-if="!collapsed">
        <div class="env-tag">v0.1.0 · Pro</div>
      </div>
    </el-aside>

    <el-container>
      <el-header height="56px" class="header">
        <div class="header-left">
          <el-button class="collapse-btn" link @click="collapsed = !collapsed">
            <el-icon size="18"><Fold v-if="!collapsed" /><Expand v-else /></el-icon>
          </el-button>
          <el-breadcrumb separator="/" class="crumb">
            <el-breadcrumb-item>{{ $route.meta?.title || '首页' }}</el-breadcrumb-item>
          </el-breadcrumb>
        </div>

        <div class="header-right">
          <el-input
            class="search-input"
            placeholder="搜索项目、数据集、模型…"
            :prefix-icon="Search"
            size="default"
            style="width: 240px"
          />
          <el-tooltip content="Label Studio" placement="bottom">
            <a class="hd-link" :href="lsUrl" target="_blank" rel="noopener">
              <el-icon size="18"><PriceTag /></el-icon>
            </a>
          </el-tooltip>
          <el-tooltip content="MinIO 控制台" placement="bottom">
            <a class="hd-link" :href="minioUrl" target="_blank" rel="noopener">
              <el-icon size="18"><Box /></el-icon>
            </a>
          </el-tooltip>
          <el-tooltip content="API 文档" placement="bottom">
            <a class="hd-link" href="/api/docs" target="_blank" rel="noopener">
              <el-icon size="18"><Document /></el-icon>
            </a>
          </el-tooltip>
          <el-badge :value="eventsCount" :hidden="!eventsCount" class="bell-badge">
            <el-button class="hd-link" link>
              <el-icon size="18"><Bell /></el-icon>
            </el-button>
          </el-badge>
          <el-tooltip :content="isDark ? '切换到浅色' : '切换到深色'" placement="bottom">
            <el-button class="hd-link" link @click="toggleTheme">
              <el-icon size="18"><Moon v-if="!isDark" /><Sunny v-else /></el-icon>
            </el-button>
          </el-tooltip>
          <el-divider direction="vertical" />
          <div class="user-area">
            <el-avatar :size="30" class="avatar">CV</el-avatar>
            <div class="user-meta">
              <div class="user-name">管理员</div>
              <div class="user-role">admin</div>
            </div>
          </div>
        </div>
      </el-header>

      <el-main class="main">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed, ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { Search, Bell, Document, Box, PriceTag, Fold, Expand, View, Moon, Sunny } from '@element-plus/icons-vue'
import { SystemApi } from '@/api'

const router = useRouter()
const collapsed = ref(false)
const eventsCount = ref(0)

// ---- 深色主题 ----
const isDark = ref(document.documentElement.getAttribute('data-theme') === 'dark')
function toggleTheme() {
  isDark.value = !isDark.value
  const theme = isDark.value ? 'dark' : 'light'
  document.documentElement.setAttribute('data-theme', theme)
  document.documentElement.classList.toggle('dark', isDark.value)
  localStorage.setItem('cv-theme', theme)
}

// 菜单按业务分组
const groupedRoutes = computed(() => {
  const children = router.options.routes[0].children.filter(r => !r.meta?.hidden)
  const groups = {
    '平台总览': ['dashboard'],
    '数据生产': ['projects', 'datasets', 'annotation'],
    '模型工坊': ['training', 'models', 'distribution'],
    '在线推理': ['cameras', 'events'],
  }
  const orderMap = {}
  Object.values(groups).forEach((arr, gi) => arr.forEach(p => orderMap[p] = gi))
  // 默认按出现顺序放进「其他」组
  const buckets = []
  Object.keys(groups).forEach(label => buckets.push({ label, items: [] }))
  buckets.push({ label: '', items: [] })
  for (const r of children) {
    let gi = orderMap[r.path]
    if (gi === undefined) gi = buckets.length - 1
    buckets[gi].items.push(r)
  }
  return buckets.filter(b => b.items.length)
})

// 这里写死，生产可改成读 /api/system/info
const lsUrl = 'http://localhost:8080'
const minioUrl = 'http://localhost:9001'

async function loadEventsCount() {
  try {
    const r = await SystemApi.events(1)
    eventsCount.value = (r.total ?? r.data?.length ?? 0) || 0
  } catch { eventsCount.value = 0 }
}
onMounted(() => { loadEventsCount(); setInterval(loadEventsCount, 30000) })
</script>

<style scoped>
.sidebar {
  background: var(--sidebar-bg);
  background: linear-gradient(180deg, #0b1220 0%, #0e1528 100%);
  display: flex;
  flex-direction: column;
  transition: width .2s;
  box-shadow: 2px 0 8px rgba(0, 0, 0, .15);
  z-index: 10;
}

/* Logo 区 */
.logo {
  height: 68px;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 16px;
  border-bottom: 1px solid var(--sidebar-divider);
  overflow: hidden;
  position: relative;
}
.logo::after {
  content: '';
  position: absolute;
  bottom: 0; left: 16px; right: 16px;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(91,138,255,.4), transparent);
}
.logo.collapsed { justify-content: center; padding: 0; }
.logo.collapsed::after { left: 8px; right: 8px; }
.logo-icon {
  width: 38px;
  height: 38px;
  border-radius: 11px;
  background: linear-gradient(135deg, var(--brand-400), var(--brand-600));
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  flex-shrink: 0;
  box-shadow: 0 4px 14px rgba(51, 102, 255, .4);
}
.logo-text { line-height: 1.15; min-width: 0; }
.logo-text .title {
  font-size: 21px;
  font-weight: 800;
  letter-spacing: 2px;
  background: linear-gradient(135deg, #ffffff 0%, #c7d7ff 50%, var(--brand-300) 100%);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  filter: drop-shadow(0 0 10px rgba(91, 138, 255, .35));
}
.logo-text .subtitle {
  font-size: 12px;
  margin-top: 3px;
  letter-spacing: 1.5px;
  color: var(--brand-300);
  display: flex;
  align-items: center;
  gap: 4px;
}
.logo-text .sub-badge {
  display: inline-block;
  padding: 0 5px;
  border-radius: 4px;
  background: linear-gradient(135deg, var(--brand-400), var(--brand-600));
  color: #fff;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.5px;
  line-height: 16px;
}

/* 菜单 */
.menu-scroll { flex: 1; }
.menu-group-label {
  color: #475569;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.6px;
  text-transform: uppercase;
  padding: 14px 18px 6px;
  list-style: none;
}
.menu-divider {
  height: 1px;
  background: var(--sidebar-divider);
  margin: 6px 14px;
  list-style: none;
}

:deep(.side-item) {
  height: 42px;
  line-height: 42px;
  border-radius: 8px;
  margin: 2px 10px;
  color: #94a3b8 !important;
}
:deep(.side-item:hover) {
  background: rgba(255, 255, 255, .05) !important;
  color: #e2e8f0 !important;
}
:deep(.side-item.is-active) {
  background: linear-gradient(90deg,
    rgba(51, 102, 255, .22) 0%,
    rgba(51, 102, 255, .08) 100%) !important;
  color: #fff !important;
  box-shadow: inset 3px 0 0 var(--brand-500);
}
:deep(.side-item.is-active .el-icon) { color: var(--brand-300); }

/* 侧栏底部 */
.sidebar-footer {
  padding: 12px 18px;
  border-top: 1px solid var(--sidebar-divider);
}
.env-tag {
  display: inline-block;
  padding: 2px 8px;
  background: rgba(51, 102, 255, .12);
  color: var(--brand-300);
  border: 1px solid rgba(51, 102, 255, .25);
  border-radius: 4px;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.4px;
}

/* 顶栏 */
.header {
  background: var(--bg-card);
  border-bottom: 1px solid var(--border-color-light);
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 20px;
  box-shadow: var(--shadow-xs);
}
.header-left { display: flex; align-items: center; gap: 8px; }
.collapse-btn { color: var(--text-secondary); padding: 6px; }
.collapse-btn:hover { color: var(--brand-500); }
.crumb { font-size: 14px; }
.crumb :deep(.el-breadcrumb__inner) { color: var(--text-primary) !important; font-weight: 600; }

.header-right {
  display: flex;
  align-items: center;
  gap: 6px;
}
.search-input :deep(.el-input__wrapper) {
  background: var(--bg-input);
  box-shadow: none;
  border-radius: 18px !important;
}
.search-input :deep(.el-input__wrapper.is-focus) {
  background: var(--bg-card);
  box-shadow: 0 0 0 2px var(--brand-200);
}
.hd-link {
  color: var(--text-secondary);
  padding: 8px;
  border-radius: 8px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  text-decoration: none;
  cursor: pointer;
}
.hd-link:hover { color: var(--brand-500); background: var(--bg-active); }

.bell-badge :deep(.el-badge__content) { transform: translateY(8px) translateX(-2px); }

.user-area {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-left: 4px;
  cursor: pointer;
}
.avatar {
  background: linear-gradient(135deg, var(--brand-400), var(--brand-600));
  color: #fff;
  font-size: 12px;
  font-weight: 700;
}
.user-meta { line-height: 1.1; }
.user-name { font-size: 13px; font-weight: 600; color: var(--text-primary); }
.user-role { font-size: 11px; color: var(--text-secondary); margin-top: 2px; }

.main { background: var(--bg-page); padding: 0; overflow-y: auto; }

.fade-enter-active, .fade-leave-active { transition: opacity .2s }
.fade-enter-from, .fade-leave-to { opacity: 0 }
</style>
