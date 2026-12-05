# 阶段二受管浏览器核验

通过受管浏览器的 Playwright 控件接口操作真实本地服务。截图均来自实际页面；不是独立 Chrome 脚本的执行报告。

- first-use-guide-and-next-actions：指南可展开，两入口分别进入找座和本人预约。
- competing-booking-recovery：真实冲突后显示重新查询/查看本人预约；重新查询后占用座位不可选，更换座位创建成功。
- lost-receipt-idempotent-retry：服务已提交但成功响应体丢失；保留原内容重试返回原预约，核对一条预约与一条创建审计。
- late-conflict-preserves-new-route：真实409被服务端暂存，切换首页后释放；首页与指南保留，未出现旧错误。
- closure-in-use：预览列出使用中及待签到记录；确认入口隐藏；未创建关闭或取消审计。
- closure-on-leave：预览列出暂离中及待签到记录；确认入口隐藏；待签到记录保持原状态。
- checkin-before-end：09:00–09:15预约在09:14:59.999999签到成功，持久化精确时间。
- checkin-at-end：同09:00–09:15场景到09:15拒绝，记录过期且仅一条过期审计；修复后隐藏无效确认并显示查看最新预约。
- layout-375：375宽度下页面与main均无水平溢出。
- layout-390：390宽度下页面与main均无水平溢出。
- database-busy-retry：真实SQLite写锁导致503，提示保留原内容重试；锁释放后创建成功。

精确时钟与响应故障只作用于临时测试实例；生产服务没有调时或故障注入接口。

- checkin-too-early-keeps-retry：窗口未开放时保留稍后重试入口，预约仍为待签到。
