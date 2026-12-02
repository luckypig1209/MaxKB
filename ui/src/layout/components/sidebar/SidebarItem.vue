<template>
  <div
    v-if="(!menu.meta || !menu.meta.hidden) && showMenu() && (!menu.children?.length || visibleChildren.length)"
    class="sidebar-item"
  >
    <el-sub-menu
      v-if="visibleChildren.length"
      :index="menu.path"
      popper-class="sidebar-container-popper"
    >
      <template #title>
        <AppIcon v-if="menu.meta && menu.meta.icon" :iconName="menuIcon" class="sidebar-icon" />

        <span class="lighter">{{ $t(menu.meta?.title as string) }}</span>
      </template>
      <sidebar-item
        v-hasPermission="child.meta?.permission"
        v-for="(child, index) in visibleChildren"
        :key="index"
        :menu="child"
        :activeMenu="activeMenu"
      >
      </sidebar-item>
    </el-sub-menu>
    <el-menu-item
      v-else
      ref="subMenu"
      :index="menu.path"
      popper-class="sidebar-popper"
      @click="clickHandle(menu)"
    >
      <template #title>
        <AppIcon v-if="menu.meta && menu.meta.icon" :iconName="menuIcon" class="sidebar-icon" />
        <span v-if="menu.meta && menu.meta.title">{{ $t(menu.meta?.title as string) }}</span>
      </template>
    </el-menu-item>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRouter, useRoute, type RouteRecordRaw } from 'vue-router'
import { isWorkFlow } from '@/utils/application'
import { isDemoHiddenPage } from '@/router/demo-hidden-pages'
const props = defineProps<{
  menu: RouteRecordRaw
  activeMenu: any
}>()

const router = useRouter()
const route = useRoute()
const visibleChildren = computed(() =>
  (props.menu.children ?? []).filter((child) => !isDemoHiddenPage(child.path)),
)
const {
  params: { id, type, from, folderId },
} = route as any

function showMenu() {
  if (isWorkFlow(type)) {
    return props.menu.name !== 'AppHitTest'
  } else {
    return true
  }
}

function clickHandle(item?: any) {
  if (isWorkFlow(type) && item?.name === 'AppSetting') {
    router.push({ path: `/application/${from}/${id}/workflow` })
  } else if (type === '4' && item?.name === 'knowledgeWorkflowSetting') {
    router.push({ path: `/knowledge/${id}/${folderId}/workflow` })
  }
}
const menuIcon = computed(() => {
  if (props.activeMenu === props.menu.path) {
    return props.menu.meta?.iconActive || props.menu?.meta?.icon
  } else {
    return props.menu?.meta?.icon
  }
})
</script>

<style scoped lang="scss">
.sidebar-item {
  .sidebar-icon {
    font-size: 20px;
    margin-top: -2px;
  }
  .el-menu-item {
    padding: 13px 12px 13px 8px !important;
    font-weight: 400;
    border-radius: 9px;
    &:hover {
      background: var(--surface2);
      color: var(--el-menu-text-color);
    }
  }
  :deep(.el-sub-menu__title) {
    padding: 13px 12px 13px 10px !important;
    &:hover {
      background: none;
      color: var(--el-color-primary);
    }
  }
  .el-sub-menu {
    .el-menu-item {
      padding-left: 43px !important;
    }
  }
  .el-menu-item.is-active {
    color: var(--accent-ink);
    background: var(--accent-soft);
    font-weight: 500;
  }
}
</style>
