import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  ['/', '学习概览', () => import('../views/HomeView.vue')],
  ['/classroom', '随堂教室', () => import('../views/Classroom.vue')],
  ['/plan', '今日计划', () => import('../views/Plan.vue')],
  ['/practice', '学测评估', () => import('../views/Practice.vue')],
  ['/growth', '成长足迹', () => import('../views/Growth.vue')],
  ['/profile', '我的档案', () => import('../views/Profile.vue')],
  ['/login', '登录', () => import('../views/Login.vue')],
  ['/register', '注册', () => import('../views/Login.vue')],
].map(([path, name, component]) => ({
  path,
  name,
  component,
  meta: { public: ['/login', '/register'].includes(path) },
}))
routes.push({
  path: '/manage',
  name: '管理中心',
  component: () => import('../manage/Console.vue'),
  meta: { management: true },
})
routes.push({ path: '/:pathMatch(.*)*', redirect: '/' })
const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})
router.beforeEach((to) => {
  const token = localStorage.getItem('sp_token')
  if (!token && !to.meta.public) return { path: '/login', query: { redirect: to.fullPath } }
  if (token && to.meta.public) return '/'
})
router.afterEach((to) => {
  document.title = to.name + ' · 学程 StudyPath'
})
export default router
