# 48 小时攻坚编年史：一个 TOS 静态发布站的诞生

> 2026-12-16 15:34 —— 2026-12-17 08:50。
> 一台 AI Agent（deploy-bot 子账号）+ 一位主账号运维，从零把
> `https://page.denghao.online` 打成公网可访问的临时发布站。
> 全程记录，含每一步的报错码与定位依据。

## 战役总览

| 阶段 | 时间 | 目标 | 结局 |
|---|---|---|---|
| ① 勘查建桶 | 12-16 15:34-15:45 | 桶 + SDK 通路 | ✅ 桶建成，预签名 URL 200 |
| ② 域名绑定 | 12-16 16:37-17:20 | CNAME + 归属校验 | ✅ page.denghao.online 生效 |
| ③ 匿名 403 之战 | 12-16 17:22-23:57 | 公网匿名读 | ✅ 挖出账号级 PAB 隐形 Boss |
| ④ HTTPS 证书 | 12-17 00:20-08:50 | 免费 TLS 全自动 | ✅ Let's Encrypt + CertBound |
| ⑤ 收官验证 | 12-17 08:50 | 端到端 200 | ✅ HTTPS 200, text/html |

---

## 阶段 ①：勘查建桶（12-16 下午）

**起点**：volc CLI 2.0.8 不支持 TOS 签名（`Unsupported Authorization Type`），
`api` 子命令签名 ServiceName 硬签成 `"api"` 也是坏的。

**转决策略**：官方 Python SDK `tos==2.9.3`。

- 桶 `page-denghao-online`（cn-beijing）创建成功
- deploy-bot 子账号权限面极窄：可用 PutObject / ListObjects / 预签名，
  bucket policy / website / lifecycle / custom domain 全部 Access Denied (EC 0003-00000012)
- **第一个可用交付**：预签名 URL 匿名访问实测 HTTP 200（有效期上限 7 天）

SDK 初见坑：`put_bucket_website` 要 `IndexDocument/ErrorDocument` 对象、
ACL 必须用 `ACLType.ACL_Public_Read` 枚举。

## 阶段 ②：域名绑定（12-16 傍晚）

绑定自定义域名报 `NeedVerifyDomainOwnership`（EC 0016-00000014，2026-06 上线的新校验）。
坑点：**官方文档不写 TXT 主机记录格式**。

- 用原始 API `CreateBucketCustomDomainToken` 拿到校验 Token（72h 有效）
- 试了 6 个候选主机名：`page` / `_tosverify.page` / `verify.page` / `_dnsauth.page` / `@` / `_tos.page` —— 全错
- **答案**：`_tos_verify.page`（相对绑定域名，zone 层是 `_tos_verify.page.denghao.online`）
- 首绑即成功；CNAME `page → page-denghao-online.tos-cn-beijing.volces.com` 公网解析生效

排障插曲：本机 curl 看到的 502 + `Server: TrustLayerSandbox` 是沙箱出口代理假象，
外网真实可达性必须用独立视角验证。

## 阶段 ③：匿名 403 之战（12-16 深夜，最大 Boss）

现象：一切配置就绪，匿名 GET 依然 403。像剥洋葱一样剥了三层：

**第 1 层：对象默认私有（EC 0003-00000032）**
TOS 新对象默认私有，桶 ACL 公共读**不会继承**到对象。
官方文档（对象 ACL 优先级高于桶 ACL）实锤。

**第 2 层：继承开关**
桶 ACLs 页底部的「上传对象ACL默认策略」开关打开后——**仍然 403**。
排除了缓存（等满 10 分钟 + 三次全新对象）。

**第 3 层：账号级「阻止公开访问」PAB（EC 0003-00000015，DetailErrCode 14006）**
定位过程：IAM 权限齐全（TOSFullAccess）却仍被拒 → deny 不来自 IAM →
官方 PAB 文档实锤：「阻止通过新建 ACL 授予公开访问」会直接拒绝
`put_object(acl=public)` 这类写请求——与观察完全吻合。
桶级 PAB 四开关早已确认全 false，唯一剩余解释 = **账号级独立一套四开关**
（入口：TOS 控制台左侧「安全设置」，2026-11 上线，文档几乎不提）。

**23:57 主账号关闭账号级 PAB → 端到端全通**：
`PutBucketPolicy ✅ put_object(acl=public-read) ✅ 桶直链+CNAME 匿名 GET 200 (text/html)`
`http://page.denghao.online/p/e1285e18/index.html` 诞生。

## 阶段 ④：HTTPS 证书（12-17 凌晨-早晨）

**付费路线死胡同**：`QuickApplyCertificate` 全部 Plan 走订单计费——
连 digicert 免费测试证书都 `BalanceNotEnough` 拒单。

**切换 Let's Encrypt（免费，全自动）**：

1. `acme.sh --issue -d page.denghao.online --dns --server letsencrypt --dns-manual` 
   → TXT `_acme-challenge.page` → DNS API 加记录 → `--renew` 续跑
2. ECC 证书签发成功；坑：`ImportCertificate` 的 PEM 必须带**真实换行**
   （手动 `\n` 转义 → `UnknownError.ObtainCertChain`；`json.dumps` 自然转义一次过）
3. 导入火山证书中心：`cert-c4e1770b…`，有效期至 2027-03-16

**最后一关：`Role must exist`（EC 0002-00000203）**

- `put_bucket_custom_domain(cert_id=…)` 400 InvalidRole
- `CreateServiceLinkedRole(ServiceName=tos)` 返回空成功——当时以为角色没建成
- 次日 CLI 攻坚：409 `RoleAlreadyExists: 'ServiceRoleForTOSAgent'` 证明**角色一直在**，
  缺的是证书中心读取策略
- 子账号权限实测：`GetRole / ListAttachedRolePolicies / AttachRolePolicy` 全部 AccessDenied
  → CLI 自助授权死路
- **主账号给 `ServiceRoleForTOSAgent` 挂 `SSLAccessTOSRolePolicy` → API 重绑一次成功**

## 阶段 ⑤：收官（12-17 08:50）

```
CertStatus: CertUnbound → CertBound
https://page.denghao.online/p/e1285e18/index.html → 200, text/html; charset=utf-8
```

## 沉淀出的可复用经验

1. **分层鉴权清单**（从内到外逐层检查）：子账号 IAM → 对象 ACL → 桶 ACL →
   桶策略 → 桶级 PAB → **账号级 PAB**。任何一层拒绝都是同一个 403 长相。
2. **「开关是独立两套」模式**：TOS 的 PAB、证书中心的授权，
   桶/账号两级配置互不通气，只查一层必然漏。
3. **免费证书替代方案**：证书服务计费拒单时，acme.sh + DNS API 全自动签发是
   零成本的完全替代，导入证书中心后接入各云产品。
4. **AI Agent 的权限边界**：能自建的（SLR 角色建出来了）≠ 能配全的
   （挂策略需要主账号）。设计自动化时要预留「主账号一次性动作」清单。
5. SDK 小坑集中营：`content=` 关键字、ACLType 枚举、桶策略传 JSON 字符串、
   PEM 真实换行、`current` 是字符串而 `profiles` 是 dict。

## 终态架构

```
写侧:  HTML 文件 → sha256[:8] → put_object(p/<hash>/index.html, 公共读, text/html)
桶侧:  website 托管 + 桶策略(Allow * GetObject p/*) + 生命周期 14 天自动清理
DNS:   page.denghao.online ──CNAME──▶ page-denghao-online.tos-cn-beijing.volces.com
TLS:   Let's Encrypt ──导入──▶ 火山证书中心 ──CertBound──▶ TOS 自定义域名
读侧:  访客 ──HTTPS 200──▶ 浏览器直接预览
```
