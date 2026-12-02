import { hasPermission, set_next_route } from '@/utils/permission/index'
import { getChildRouteList } from '@/router/common'
import NProgress from 'nprogress'
import { getPermissionRoute } from '@/router/common'
import {
  createRouter,
  createWebHistory,
  type NavigationGuardNext,
  type RouteLocationNormalized,
  type RouteRecordName,
} from 'vue-router'
import useStore from '@/stores'
import { routes } from '@/router/routes'
import { isDemoHiddenPage } from '@/router/demo-hidden-pages'
NProgress.configure({ showSpinner: false, speed: 500, minimum: 0.3 })
const router = createRouter({
  history: createWebHistory(window.MaxKB?.prefix ? window.MaxKB?.prefix : import.meta.env.BASE_URL),
  routes: routes,
})

// 路由前置拦截器
router.beforeEach(
  async (to: RouteLocationNormalized, from: RouteLocationNormalized, next: NavigationGuardNext) => {
    NProgress.start()

    // Legacy management URLs occasionally carried a session token in the
    // query string.  Never adopt it, and remove it before the URL can enter
    // browser history.  Local account login continues through /login.
    if (Object.prototype.hasOwnProperty.call(to.query, 'token')) {
      const query = { ...to.query }
      delete query.token
      next({ path: to.path, query, hash: to.hash, replace: true })
      return
    }

    const demoHidden = isDemoHiddenPage(to.path) || to.matched.some(({ path }) => isDemoHiddenPage(path))
    if (to.name === '404' && !demoHidden) {
      next()
      return
    }
    const { user, login } = useStore()

    const notAuthRouteNameList = [
      'login', 'PortalSso', 'ForgotPassword', 'ResetPassword', 'Chat', 'UserLogin', 'OpportunityEmbed',
    ]

    if (!notAuthRouteNameList.includes(to.name ? to.name.toString() : '')) {
      const token = login.getToken()
      if (!token) {
        next({
          path: '/login',
        })
        return
      }
      if (!user.userInfo) {
        await user.profile()
      }
    }
    if (demoHidden) {
      next({ name: 'home-index', replace: true })
      return
    }
    set_next_route(to)
    // 判断是否有菜单权限
    if (to.meta.permission ? hasPermission(to.meta.permission as any, 'OR') : true) {
      if(to.name=='noPermissionD'){
         const n = getPermissionRoute(routes, to)
         if(n.name=='noPermission'){
          next()
          return
         }else{
          next(n)
          return
         }
      }else{
        next()
      }
    } else {
      const n = getPermissionRoute(routes, to)
      next(n)
    }
  },
)
router.afterEach(() => {
  NProgress.done()
})
export const getChildRouteListByPathAndName = (path: any, name?: RouteRecordName | any) => {
  return getChildRouteList(routes, path, name).filter((item) => !isDemoHiddenPage(item.path))
}

export default router
