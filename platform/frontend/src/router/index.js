import { createRouter, createWebHistory } from 'vue-router'

const Layout = () => import('@/layouts/MainLayout.vue')

const routes = [
  {
    path: '/',
    component: Layout,
    redirect: '/dashboard',
    children: [
      { path: 'dashboard', name: 'dashboard', component: () => import('@/views/Dashboard.vue'),
        meta: { title: '总览', icon: 'DataAnalysis' } },
      { path: 'projects', name: 'projects', component: () => import('@/views/Projects.vue'),
        meta: { title: '项目管理', icon: 'Folder' } },
      { path: 'datasets', name: 'datasets', component: () => import('@/views/DatasetList.vue'),
        meta: { title: '数据集', icon: 'PictureFilled' } },
      { path: 'datasets/:id', name: 'dataset-detail', component: () => import('@/views/DatasetDetail.vue'),
        meta: { title: '数据集详情', hidden: true } },
      { path: 'annotation/:projectId', name: 'annotation', component: () => import('@/views/Annotation.vue'),
        meta: { title: '标注', hidden: true } },
      { path: 'training', name: 'training', component: () => import('@/views/Training.vue'),
        meta: { title: '训练任务', icon: 'Cpu' } },
      { path: 'models', name: 'models', component: () => import('@/views/Models.vue'),
        meta: { title: '模型库', icon: 'MagicStick' } },
      { path: 'distribution', name: 'distribution', component: () => import('@/views/Distribution.vue'),
        meta: { title: '模型分发', icon: 'Promotion' } },
      { path: 'plugins', name: 'plugins', component: () => import('@/views/Plugins.vue'),
        meta: { title: '业务插件', icon: 'Box', hidden: true } },
      { path: 'cameras', name: 'cameras', component: () => import('@/views/Cameras.vue'),
        meta: { title: '摄像头', icon: 'VideoCamera' } },
      { path: 'events', name: 'events', component: () => import('@/views/Events.vue'),
        meta: { title: '事件/任务', icon: 'Bell' } },
    ],
  },
]

export default createRouter({
  history: createWebHistory(),
  routes,
})

