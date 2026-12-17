# tos-flash-publish ⚡

> 火山引擎 TOS 临时静态发布站 —— 从 403 到 HTTPS 全绿的 48 小时实战沉淀
>
> 把一个 HTML 文件变成 `https://<你的域名>/p/<8位哈希>/index.html`，
> 公网可访问、浏览器直接预览、14 天自动过期清理。

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org)
[![TOS SDK](https://img.shields.io/badge/tos--sdk-2.9.3-orange.svg)](https://www.volcengine.com/docs/6349/103126)

## 这是什么

一个极简的「临时发布」工具链，适用于：给同事甩一个演示页、给活动做一页 H5、
给 AI Agent 产出物找个公网地址——传上去就有 HTTPS 链接，两周后自动消失，不占运维心智。

**完整踩坑故事（3 大 Boss、30+ 排障回合）见 [docs/JOURNEY.md](docs/JOURNEY.md)，
可视化版发布在 <https://page.denghao.online>（`p/` 路径下，14 天一换）。**

## 快速开始

```bash
pip install tos>=2.9.3

export VOLC_ACCESSKEY=AKLTxxxx
export VOLC_SECRETKEY=xxxx

# 一次性: 建桶 + 网站托管 + 14天生命周期 + 公共读策略 + 自定义域名
python3 setup_bucket.py --bucket my-publish --domain pub.example.com

# 日常: 一条命令发布
python3 publish.py ./hello.html
# -> https://pub.example.com/p/a1b2c3d4/index.html
```

## 它替你处理了什么

| 能力 | 实现 |
|---|---|
| 内容寻址 | `sha256[:8]` 作为对象路径，同内容重复发布天然幂等 |
| 匿名访问 | `ACL_Public_Read` 对象 ACL + 允许 `*` 读 `p/*` 的桶策略双保险 |
| 浏览器预览 | `Content-Type: text/html; charset=utf-8`（否则会变成下载） |
| 自动过期 | 生命周期规则：`p/` 前缀对象 14 天自动清理 |
| HTTPS | Let's Encrypt 免费证书（acme.sh DNS-01）→ 火山证书中心 → `CertBound` |
| 凭证安全 | 只走环境变量 / `~/.volcengine/config.json`，代码零密钥 |

## 权限清单（子账号最小集）

```
TOS: CreateBucket / PutBucketACL / PutObject / PutObjectAcl / PutBucketWebsite /
     PutBucketLifecycle / PutBucketPolicy / PutBucketCustomDomain
IAM: CreateServiceLinkedRole          # 绑 HTTPS 证书时用
证书中心: ImportCertificate / CertificateGetInstanceList
DNS: CreateRecord / DeleteRecord      # acme.sh DNS-01 与域名归属校验
```

主账号侧还有两个一次性动作（详见 JOURNEY.md Boss ②③）：

1. TOS 控制台「安全设置」：**桶级 + 账号级**两套「阻止公开访问」全部关闭
2. 给 `ServiceRoleForTOSAgent` 服务关联角色挂 `SSLAccessTOSRolePolicy`

## 踩坑速查（血泪浓缩）

| 症状 | 根因 | 解法 |
|---|---|---|
| 匿名 GET 403 (EC 0003-00000032) | 新对象默认私有，桶 ACL 不继承 | `put_object(acl=ACLType.ACL_Public_Read)` |
| 带 ACL 上传也 403 (EC 0003-00000015) | **账号级**「阻止公开访问」未关 | 控制台左侧「安全设置」单独一套开关 |
| 域名绑定 401 (EC 0016-00000014) | 域名归属校验 | TXT 主机记录 `_tos_verify.<域名子段>` |
| 绑证书 400 "Role must exist" (EC 0002-00000203) | 跨服务授权角色缺策略 | `ServiceRoleForTOSAgent` + `SSLAccessTOSRolePolicy` |
| `put_object` TypeError | SDK 要求 `content=` 关键字 | 别用位置参数 |
| `invalid acl type` | acl 必须是枚举 | `ACLType.ACL_Public_Read`，不是字符串 |
| `Policy has invalid action` | 桶策略 action 写错 | 合法形如 `tos:GetObject`，没有 `tos:Get` |
| 证书导入 ObtainCertChain 报错 | PEM 手工转义 `\n` | 传真实换行（`json.dumps` 自然处理） |
| 页面点开是下载不是预览 | Content-Type 缺失 | 上传时带 `text/html; charset=utf-8` |

## 目录结构

```
├── publish.py        # 一键发布（日常用这个）
├── setup_bucket.py   # 一次性基础设施
├── docs/JOURNEY.md   # 48 小时攻坚编年史
├── site/index.html   # 攻坚故事的可视化长页（发布到 TOS 的那份）
└── LICENSE
```

## License

MIT
