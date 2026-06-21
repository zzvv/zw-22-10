<template>
  <div>
    <div class="toolbar">
      <el-button type="primary" @click="openDialog()">新建订单</el-button>
      <el-select v-model="filterStatus" placeholder="状态" clearable style="width: 140px; margin-left: 12px;">
        <el-option label="进行中" value="active" />
        <el-option label="已停课" value="paused" />
        <el-option label="已转课" value="transferred" />
        <el-option label="已退款" value="refunded" />
        <el-option label="已完成" value="completed" />
      </el-select>
    </div>
    <el-table :data="filteredList" size="small" border>
      <el-table-column prop="pet.name" label="宠物" width="100" />
      <el-table-column prop="course.name" label="课程" width="140" />
      <el-table-column prop="trainer.name" label="教练" width="100" />
      <el-table-column prop="total_sessions" label="总课时" width="80" />
      <el-table-column prop="used_sessions" label="已用" width="70" />
      <el-table-column prop="remaining_sessions" label="剩余" width="70" />
      <el-table-column prop="amount" label="金额" width="100" />
      <el-table-column prop="status" label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="statusTagType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="260">
        <template #default="{ row }">
          <el-button size="small" text @click="openDialog(row)">编辑</el-button>
          <el-button
            v-if="row.status === 'active'"
            size="small" text type="warning"
            :disabled="!canManageOrder(row)"
            @click="openStatusDialog(row, 'paused')">停课</el-button>
          <el-button
            v-if="row.status === 'active' || row.status === 'paused'"
            size="small" text type="primary"
            :disabled="!canManageOrder(row)"
            @click="openStatusDialog(row, 'transferred')">转课</el-button>
          <el-button
            v-if="row.status === 'active' || row.status === 'paused'"
            size="small" text type="danger"
            :disabled="!canManageOrder(row)"
            @click="openStatusDialog(row, 'refunded')">退款</el-button>
          <el-button v-if="row.status === 'paused'" size="small" text type="success" @click="doResume(row)">恢复</el-button>
          <el-button size="small" text type="danger" @click="remove(row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑订单' : '新建订单'" width="520px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="宠物">
          <el-select v-model="form.pet_id" filterable style="width: 100%">
            <el-option v-for="p in pets" :key="p.id" :label="p.name + ' - ' + p.owner?.name" :value="p.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="课程">
          <el-select v-model="form.course_id" filterable style="width: 100%" @change="onCourseChange">
            <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="教练">
          <el-select v-model="form.trainer_id" filterable style="width: 100%">
            <el-option v-for="s in trainers" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="课时数"><el-input-number v-model="form.total_sessions" :min="1" style="width: 100%" /></el-form-item>
        <el-form-item label="金额"><el-input-number v-model="form.amount" :min="0" :precision="2" style="width: 100%" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="statusDialogVisible" :title="statusDialogTitle" width="520px">
      <div v-if="statusAction === 'paused'" style="margin-bottom: 16px;">
        <p>确认停课？该订单下所有待上课时将被取消，剩余课时保留。</p>
        <p>当前剩余课时：<strong>{{ statusTargetRow?.remaining_sessions }}</strong></p>
      </div>
      <div v-if="statusAction === 'refunded'" style="margin-bottom: 16px;">
        <p>确认退款？该订单下所有待上课时将被取消，操作不可逆。</p>
        <p>当前剩余课时：<strong>{{ statusTargetRow?.remaining_sessions }}</strong></p>
      </div>
      <div v-if="statusAction === 'transferred'">
        <p style="margin-bottom: 12px;">转课将取消当前订单待上课时，并将剩余课时转入新课程订单。</p>
        <p style="margin-bottom: 12px;">当前剩余课时：<strong>{{ statusTargetRow?.remaining_sessions }}</strong></p>
        <el-form label-width="90px">
          <el-form-item label="目标课程">
            <el-select v-model="transferForm.transfer_course_id" filterable style="width: 100%">
              <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="目标教练">
            <el-select v-model="transferForm.transfer_trainer_id" filterable clearable style="width: 100%" placeholder="默认原教练">
              <el-option v-for="s in trainers" :key="s.id" :label="s.name" :value="s.id" />
            </el-select>
          </el-form-item>
        </el-form>
      </div>
      <template #footer>
        <el-button @click="statusDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitStatusChange">确认</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listTrainingOrders, createTrainingOrder, updateTrainingOrder, deleteTrainingOrder, changeOrderStatus } from '../api/trainingOrder.js'
import { listPets } from '../api/pet.js'
import { listTrainingCourses } from '../api/trainingCourse.js'
import { listStaff } from '../api/staff.js'

const list = ref([])
const pets = ref([])
const courses = ref([])
const staff = ref([])
const filterStatus = ref('')
const dialogVisible = ref(false)
const form = ref({})

const statusDialogVisible = ref(false)
const statusAction = ref('')
const statusTargetRow = ref(null)
const transferForm = ref({ transfer_course_id: null, transfer_trainer_id: null })

const STATUS_MAP = {
  active: { label: '进行中', type: 'primary' },
  paused: { label: '已停课', type: 'warning' },
  transferred: { label: '已转课', type: 'info' },
  refunded: { label: '已退款', type: 'danger' },
  completed: { label: '已完成', type: 'success' }
}

const trainers = computed(() => staff.value.filter(s => s.role === 'trainer'))
const filteredList = computed(() => {
  if (!filterStatus.value) return list.value
  return list.value.filter(o => o.status === filterStatus.value)
})
const statusDialogTitle = computed(() => {
  const map = { paused: '停课确认', refunded: '退款确认', transferred: '转课确认' }
  return map[statusAction.value] || '操作确认'
})

function statusLabel(status) {
  return STATUS_MAP[status]?.label || status
}

function statusTagType(status) {
  return STATUS_MAP[status]?.type || 'info'
}

function canManageOrder(row) {
  if (!row) return false
  const used = Number(row.used_sessions) || 0
  const total = Number(row.total_sessions) || 0
  return used > 0 && used < total
}

function onCourseChange(cid) {
  const c = courses.value.find(x => x.id === cid)
  if (c) {
    form.value.total_sessions = c.session_count
    form.value.amount = c.price
  }
}

async function load() {
  list.value = await listTrainingOrders()
  pets.value = await listPets()
  courses.value = await listTrainingCourses()
  staff.value = await listStaff()
}

function openDialog(row = null) {
  form.value = row ? { ...row } : { total_sessions: 1, amount: 0 }
  dialogVisible.value = true
}

async function submit() {
  const data = { ...form.value }
  if (data.id) {
    await updateTrainingOrder(data.id, data)
  } else {
    await createTrainingOrder(data)
  }
  dialogVisible.value = false
  await load()
}

function openStatusDialog(row, action) {
  if (!canManageOrder(row)) {
    ElMessage.warning('只有已上课且未满总课时的订单才能执行此操作')
    return
  }
  statusAction.value = action
  statusTargetRow.value = row
  transferForm.value = { transfer_course_id: null, transfer_trainer_id: null }
  statusDialogVisible.value = true
}

async function submitStatusChange() {
  const payload = { status: statusAction.value }
  if (statusAction.value === 'transferred') {
    if (!transferForm.value.transfer_course_id) {
      ElMessage.warning('请选择目标课程')
      return
    }
    payload.transfer_course_id = transferForm.value.transfer_course_id
    if (transferForm.value.transfer_trainer_id) {
      payload.transfer_trainer_id = transferForm.value.transfer_trainer_id
    }
  }
  try {
    await changeOrderStatus(statusTargetRow.value.id, payload)
    ElMessage.success('操作成功')
    statusDialogVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '操作失败')
  }
}

async function doResume(row) {
  await ElMessageBox.confirm('确认恢复该订单？恢复后可继续排课。', '恢复确认', { type: 'info' })
  try {
    await changeOrderStatus(row.id, { status: 'active' })
    ElMessage.success('已恢复')
    await load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '操作失败')
  }
}

async function remove(id) {
  await ElMessageBox.confirm('确认删除该订单？', '提示', { type: 'warning' })
  await deleteTrainingOrder(id)
  await load()
}

onMounted(load)
</script>

<style scoped>
.toolbar { margin-bottom: 12px; }
</style>
