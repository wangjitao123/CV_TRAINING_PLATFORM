<template>
  <div class="page">
    <div class="page-header">
      <div class="ph-row">
        <div>
          <div class="ph-title">
            <el-button :icon="Back" link @click="$router.back()" />
            <el-icon><Folder /></el-icon>
            {{ ds?.name || '数据集' }}
            <el-tag type="info" size="small" effect="light">ID #{{ ds?.id }}</el-tag>
            <el-tag type="success" size="small" effect="light">共 {{ ds?.image_count || 0 }} 张</el-tag>
          </div>
          <div class="ph-desc">上传 / 抽帧 / 增强 / AI 预标 → 推送 Label Studio 标注</div>
        </div>
        <div class="ph-actions">
          <el-upload :auto-upload="true" :show-file-list="false" :http-request="upload" multiple>
            <el-button :icon="Upload">上传图片</el-button>
          </el-upload>
          <el-button :icon="VideoCamera" @click="openExtractDlg">视频抽帧</el-button>
          <el-button :icon="Picture" @click="augDlg = true">数据增强</el-button>
          <el-button type="primary" :icon="MagicStick" :loading="prelabeling" @click="openPrelabelDlg">AI 预标</el-button>
          <el-button type="warning" :icon="Promotion" @click="pushLS">推送 LS</el-button>
        </div>
      </div>
    </div>

    <!-- 数据集详情主体 -->
    <div class="content-card" v-loading="loading">
      <div class="cc-header">
        <span class="cc-title">
          <el-icon><PictureFilled /></el-icon>
          图片预览（{{ uncertainty ? '难例视图 · ' : '' }}共 {{ totalImages }} 张，当前第 {{ currentPage }}/{{ Math.ceil(totalImages / pageSize) || 1 }} 页）
        </span>
        <div class="filter-bar">
          <el-switch v-model="uncertainty" active-text="只看难例"
                     inline-prompt @change="loadImages" />
          <template v-if="uncertainty">
            <span class="muted">conf ∈ ({{ confMin }}, {{ confMax }}]</span>
            <el-slider v-model="confRange" range :min="0.05" :max="0.95"
                       :step="0.05" style="width:160px" @change="loadImages" />
          </template>
          <el-button size="small" :icon="Refresh" @click="loadImages">刷新</el-button>
        </div>
      </div>
      <div class="cc-body" style="padding:16px">
        <div v-if="!images.length" class="empty-state">
          <div class="es-icon"><el-icon size="28"><PictureFilled /></el-icon></div>
          <div class="es-text">
            <span v-if="uncertainty">没有命中难例区间的图。可以拉宽阈值或先点 AI 预标。</span>
            <span v-else>还没有图片。上传或视频抽帧后会出现在这里。</span>
          </div>
        </div>
        <el-row :gutter="12" v-else>
          <el-col :xs="12" :sm="8" :md="6" :lg="4" v-for="img in images" :key="img.id" style="margin-bottom:12px">
            <div class="img-card">
              <div class="img-wrap">
                <el-image :src="img.url" fit="cover" lazy
                          style="width:100%;height:130px"
                          :preview-src-list="[img.url]" />
                <el-tag v-if="img.ann_count > 0"
                        type="success" size="small" effect="dark"
                        class="img-badge-r">
                  {{ img.ann_count }}
                </el-tag>
                <el-tag v-if="img.min_conf != null"
                        :type="confTagType(img.min_conf)" size="small" effect="dark"
                        class="img-badge-l">
                  {{ img.min_conf.toFixed(2) }}
                </el-tag>
                <div class="img-overlay">
                  <el-button type="danger" :icon="Delete" size="small" circle @click="delImg(img)" />
                </div>
              </div>
              <div class="img-info">
                <span class="muted">#{{ img.id }} · {{ img.width }}×{{ img.height }}</span>
              </div>
            </div>
          </el-col>
        </el-row>
        <!-- 分页组件 -->
        <div style="display:flex;justify-content:center;margin-top:16px">
          <el-pagination
            v-model:current-page="currentPage"
            v-model:page-size="pageSize"
            :page-sizes="[12, 24, 48, 60, 120]"
            :total="totalImages"
            layout="total, sizes, prev, pager, next, jumper"
            @size-change="handleSizeChange"
            @current-change="handleCurrentChange"
          />
        </div>
      </div>
    </div>

    <!-- 抽帧对话框 -->
    <el-dialog v-model="extractDlg" title="从视频抽帧" width="560px">
      <el-form :model="ef" label-width="100px">
        <el-form-item label="视频来源">
          <el-radio-group v-model="ef.mode">
            <el-radio-button label="upload">上传本地视频</el-radio-button>
            <el-radio-button label="stream">RTSP/HTTP 流</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="ef.mode === 'upload'" label="视频文件">
          <el-upload
            :auto-upload="false"
            :limit="1"
            :on-change="(f) => ef.videoFile = f.raw"
            :on-remove="() => ef.videoFile = null"
            accept="video/*,.mp4,.avi,.mov,.mkv,.flv,.wmv"
          >
            <el-button :icon="Upload">选择视频文件</el-button>
          </el-upload>
          <div class="muted">支持 mp4/avi/mov/mkv/flv，最大 500MB，和图片一样不用填容器路径</div>
        </el-form-item>
        <el-form-item v-else label="流地址">
          <el-input v-model="ef.source" placeholder="rtsp://user:pwd@host:554/... 或 http://..." />
          <div class="muted">适合摄像头实时流，或 worker 容器能访问到的本地路径</div>
        </el-form-item>
        <el-form-item label="抽帧间隔"><el-input-number v-model="ef.frame_stride" :min="1" /></el-form-item>
        <el-form-item label="最多抽几张"><el-input-number v-model="ef.max_save" :min="1" :max="5000" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="extractDlg = false">取消</el-button>
        <el-button type="primary" :loading="extracting" @click="doExtract">开始</el-button>
      </template>
    </el-dialog>

    <!-- 数据增强对话框 -->
    <el-dialog v-model="augDlg" title="数据增强 (Albumentations)" width="560px">
      <el-form :model="aug" label-width="120px">
        <el-form-item label="每张原图生成">
          <el-input-number v-model="aug.multiplier" :min="1" :max="100" />
          <span class="muted" style="margin-left:8px">
            10 张原图 × {{ aug.multiplier }} = 约 {{ 10 * aug.multiplier }} 张
          </span>
        </el-form-item>
        <el-form-item label="增强强度">
          <el-radio-group v-model="aug.strength">
            <el-radio-button label="light">轻 (翻转+亮度)</el-radio-button>
            <el-radio-button label="medium">中 (推荐)</el-radio-button>
            <el-radio-button label="strong">强 (含旋转/噪声/阴影)</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="同步标注">
          <el-switch v-model="aug.copy_annotations" active-text="把 bbox 一起变换" inline-prompt />
          <div class="muted">原图已有的 bbox 会随图旋转/翻转/平移同步移动</div>
        </el-form-item>
        <el-form-item label="写入位置">
          <el-radio-group v-model="aug.where">
            <el-radio-button label="self">写回当前数据集</el-radio-button>
            <el-radio-button label="other">写到其他数据集</el-radio-button>
          </el-radio-group>
          <el-select v-if="aug.where === 'other'" v-model="aug.target_dataset_id"
                     placeholder="选目标数据集" style="margin-top:6px;width:100%">
            <el-option v-for="d in otherDs" :key="d.id"
                       :label="`#${d.id} ${d.name}（${d.image_count} 张）`" :value="d.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="augDlg = false">取消</el-button>
        <el-button type="primary" :loading="augmenting" @click="doAugment">开始增强</el-button>
      </template>
    </el-dialog>

    <!-- AI 预标对话框 -->
    <el-dialog v-model="prelabelDlg" title="AI 预标注" width="600px">
      <el-form label-width="110px">
        <el-form-item label="预标方式">
          <el-radio-group v-model="pl.mode" @change="onModeChange">
            <el-radio-button label="model">使用已有模型</el-radio-button>
            <el-radio-button label="world">开放词汇 (YOLO-World)</el-radio-button>
            <el-radio-button label="coco">COCO 通用 (yolov8n)</el-radio-button>
          </el-radio-group>
          <div class="muted" style="margin-top:4px">
            <span v-if="pl.mode === 'model'">从模型库挑一个你训过的模型来预标</span>
            <span v-else-if="pl.mode === 'world'">无需训练，直接输入想检测的类名（中/英文都行）</span>
            <span v-else>用 COCO 80 类模型，仅适合 person/car/bottle 等通用物体</span>
          </div>
        </el-form-item>

        <el-form-item v-if="pl.mode === 'model'" label="选择模型">
          <el-select v-model="pl.model_id" filterable placeholder="选择模型" @change="onModelChange" style="width:100%">
            <el-option v-for="m in models" :key="m.id"
                       :label="`#${m.id} ${m.name}@${m.version} (${m.task_type})`" :value="m.id" />
          </el-select>
          <div v-if="pl.modelClasses.length" class="muted" style="margin-top:4px">
            模型支持类别：{{ pl.modelClasses.join(', ') }}
          </div>
        </el-form-item>

        <el-form-item v-if="pl.mode === 'world'" label="目标类别">
          <el-select v-model="pl.classes" multiple filterable allow-create
                     default-first-option :reserve-keyword="false"
                     placeholder="输入后回车，例如：安全帽 / 反光背心 / 手套 / hat" style="width:100%" />
          <div class="muted" style="margin-top:4px">
            可以从已标过的类里直接选：
            <el-tag v-for="c in pl.usedClasses" :key="c" type="info" size="small"
                    style="margin:2px;cursor:pointer" @click="addUsedClass(c)">+ {{ c }}</el-tag>
          </div>
        </el-form-item>

        <el-form-item v-if="pl.mode === 'model'" label="只保留类别（可选）">
          <el-select v-model="pl.classes" multiple filterable :reserve-keyword="false"
                     placeholder="留空 = 保留模型预测的全部类" style="width:100%">
            <el-option v-for="c in pl.modelClasses" :key="c" :label="c" :value="c" />
          </el-select>
        </el-form-item>

        <el-form-item label="置信度阈值">
          <el-slider v-model="pl.conf" :min="0.05" :max="0.9" :step="0.05" show-input />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="prelabelDlg = false">取消</el-button>
        <el-button type="primary" :loading="prelabeling" @click="doPrelabel">开始预标</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Upload, VideoCamera, MagicStick, Promotion, Refresh, Back, Picture, Folder, PictureFilled, Delete } from '@element-plus/icons-vue'
import { DatasetApi, ImageApi, ModelApi } from '@/api'

const route = useRoute()
const did = computed(() => Number(route.params.id))
const ds = ref(null)
const images = ref([])
const loading = ref(false)
const prelabeling = ref(false)
const extractDlg = ref(false)
const extracting = ref(false)
const ef = ref({ mode: 'upload', videoFile: null, source: '', frame_stride: 30, max_save: 200 })

function openExtractDlg() {
  // 每次打开重置表单，避免残留上次选的文件
  ef.value = { mode: 'upload', videoFile: null, source: '', frame_stride: 30, max_save: 200 }
  extractDlg.value = true
}

// 分页相关
const currentPage = ref(1)
const pageSize = ref(24)
const totalImages = ref(0)

// 数据增强
const augDlg = ref(false)
const augmenting = ref(false)
const aug = ref({
  multiplier: 20,
  strength: 'medium',
  copy_annotations: true,
  where: 'self',
  target_dataset_id: null,
})
const otherDs = ref([])

// 难例视图
const uncertainty = ref(false)
const confRange = ref([0.3, 0.6])
const confMin = computed(() => confRange.value[0])
const confMax = computed(() => confRange.value[1])
function confTagType(c) {
  if (c < 0.4) return 'danger'
  if (c < 0.7) return 'warning'
  return ''
}

// 监听难例视图切换，重置分页
watch(uncertainty, () => {
  currentPage.value = 1
})

// AI 预标弹窗状态
const prelabelDlg = ref(false)
const models = ref([])
const pl = ref({
  mode: 'world',
  model_id: null,
  modelClasses: [],   // 选定模型的内置 names
  usedClasses: [],    // 数据集已存在的标注类（供 YOLO-World 一键加进 classes）
  classes: [],        // 用户最终选/输入的类
  conf: 0.25,
})

async function loadDs() { ds.value = (await DatasetApi.get(did.value)).data }
async function loadImages() {
  loading.value = true
  try {
    const extra = uncertainty.value
      ? { uncertainty: true, conf_min: confMin.value, conf_max: confMax.value }
      : {}
    const offset = (currentPage.value - 1) * pageSize.value
    const result = await ImageApi.list(did.value, pageSize.value, offset, extra)
    images.value = result.data
    // 如果返回了总数，更新它；否则保持当前值
    if (result.total !== undefined) {
      totalImages.value = result.total
    }
  } finally { loading.value = false }
}

function handleSizeChange(val) {
  pageSize.value = val
  currentPage.value = 1
  loadImages()
}

function handleCurrentChange(val) {
  currentPage.value = val
  loadImages()
}

async function upload({ file }) {
  await ImageApi.upload(did.value, file)
  ElMessage.success(`上传 ${file.name}`)
  currentPage.value = 1
  await loadImages(); await loadDs()
}
async function delImg(img) {
  await ImageApi.remove(img.id)
  ElMessage.success('已删除')
  // 如果当前页只有一张图且不是第一页，回到上一页
  if (images.value.length === 1 && currentPage.value > 1) {
    currentPage.value -= 1
  }
  await loadImages()
}

async function doExtract() {
  extracting.value = true
  try {
    let r
    if (ef.value.mode === 'upload') {
      if (!ef.value.videoFile) {
        extracting.value = false
        return ElMessage.warning('请选择视频文件')
      }
      r = await DatasetApi.extractFramesUpload(
        did.value, ef.value.videoFile, ef.value.frame_stride, ef.value.max_save
      )
    } else {
      if (!ef.value.source) {
        extracting.value = false
        return ElMessage.warning('请填视频流地址')
      }
      r = await DatasetApi.extractFrames(did.value, {
        source: ef.value.source,
        frame_stride: ef.value.frame_stride,
        max_save: ef.value.max_save,
      })
    }
    ElMessage.success(`已提交抽帧任务 ${r.data.task_id}`)
    extractDlg.value = false
    setTimeout(loadImages, 3000)
  } finally { extracting.value = false }
}

async function doAugment() {
  if (aug.value.where === 'other' && !aug.value.target_dataset_id) {
    return ElMessage.warning('请选择目标数据集')
  }
  augmenting.value = true
  try {
    const params = {
      multiplier: aug.value.multiplier,
      strength: aug.value.strength,
      copy_annotations: aug.value.copy_annotations,
    }
    if (aug.value.where === 'other') params.target_dataset_id = aug.value.target_dataset_id
    const r = await DatasetApi.augment(did.value, params)
    ElMessage.success(`已提交增强任务 ${r.data.task_id}，几秒后自动刷新`)
    augDlg.value = false
    setTimeout(() => { loadImages(); loadDs() }, 5000)
    setTimeout(() => { loadImages(); loadDs() }, 20000)
    setTimeout(() => { loadImages(); loadDs() }, 60000)
  } finally { augmenting.value = false }
}
async function prelabel() {
  prelabeling.value = true
  try {
    const r = await DatasetApi.prelabel(did.value, { conf: 0.25 })
    ElMessage.success(`已提交预标任务 ${r.data.task_id}，几秒后自动刷新`)
    // worker 跑完前轮询刷新缩略图角标
    setTimeout(loadImages, 5000)
    setTimeout(loadImages, 15000)
  } finally { prelabeling.value = false }
}
async function openPrelabelDlg() {
  prelabelDlg.value = true
  // 拉模型库 + 数据集已用类
  try {
    if (ds.value?.project_id) models.value = (await ModelApi.list(ds.value.project_id)).data || []
    else models.value = (await ModelApi.list()).data || []
  } catch (e) { models.value = [] }
  try {
    pl.value.usedClasses = (await DatasetApi.usedClasses(did.value)).data?.classes || []
    // 默认把已有类填进去，方便一键 YOLO-World 预标
    if (pl.value.mode === 'world' && pl.value.classes.length === 0) {
      pl.value.classes = [...pl.value.usedClasses]
    }
  } catch (e) { pl.value.usedClasses = [] }
}
function onModeChange() {
  pl.value.classes = []
  pl.value.modelClasses = []
  pl.value.model_id = null
  if (pl.value.mode === 'world') {
    pl.value.classes = [...(pl.value.usedClasses || [])]
  }
}
async function onModelChange(mid) {
  if (!mid) return
  try {
    const r = await ModelApi.classes(mid)
    pl.value.modelClasses = r.data?.classes || []
  } catch { pl.value.modelClasses = [] }
}
function addUsedClass(c) {
  if (!pl.value.classes.includes(c)) pl.value.classes.push(c)
}
async function doPrelabel() {
  const params = { conf: pl.value.conf }
  if (pl.value.mode === 'model') {
    if (!pl.value.model_id) return ElMessage.warning('请选择模型')
    params.model_id = pl.value.model_id
  } else if (pl.value.mode === 'world') {
    if (!pl.value.classes.length) return ElMessage.warning('请输入至少一个类别')
    params.model_path = 'yolov8s-worldv2.pt'
  } else { // coco
    params.model_path = 'yolov8n.pt'
  }
  if (pl.value.classes.length) params.class_names = pl.value.classes.join(',')

  prelabeling.value = true
  try {
    const r = await DatasetApi.prelabel(did.value, params)
    ElMessage.success(`已提交预标任务 ${r.data.task_id}，几秒后自动刷新`)
    prelabelDlg.value = false
    setTimeout(loadImages, 5000)
    setTimeout(loadImages, 15000)
    setTimeout(loadImages, 30000)
  } finally { prelabeling.value = false }
}
async function pushLS() {
  const r = await DatasetApi.pushToLS(did.value)
  ElMessage.success(`已推送 ${r.data.imported} 张到 Label Studio`)
}

onMounted(async () => {
  await loadDs(); await loadImages()
  // 拉同项目下其他数据集，给"写到其他数据集"用
  try {
    const all = (await DatasetApi.list(ds.value?.project_id)).data || []
    otherDs.value = all.filter(d => d.id !== did.value)
  } catch (e) { otherDs.value = [] }
})
</script>

<style scoped>
.img-card {
  border: 1px solid var(--border-color-light);
  border-radius: var(--radius-md);
  overflow: hidden;
  transition: box-shadow .2s, transform .2s;
  background: var(--bg-card);
}
.img-card:hover { box-shadow: var(--shadow-md); transform: translateY(-2px); }
.img-wrap { position: relative; overflow: hidden; }
.img-wrap .el-image { display: block; }
.img-badge-r { position: absolute; top: 6px; right: 6px; }
.img-badge-l { position: absolute; top: 6px; left: 6px; }
.img-overlay {
  position: absolute; inset: 0;
  background: rgba(0,0,0,.35);
  display: flex; align-items: center; justify-content: center;
  opacity: 0; transition: opacity .2s;
}
.img-wrap:hover .img-overlay { opacity: 1; }
.img-info {
  padding: 6px 8px; text-align: center;
  border-top: 1px solid var(--border-color-light);
  background: var(--bg-stripe);
}
</style>

