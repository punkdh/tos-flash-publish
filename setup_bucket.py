#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tos-flash-publish · 一次性基础设施
初始化一个「公共静态发布桶」: 桶 + 网站托管 + 14天自动清理 + 公共读桶策略 +
自定义域名(含 HTTPS 证书绑定)。只需要跑一次。

用法:
    export VOLC_ACCESSKEY=AKLTxxxx
    export VOLC_SECRETKEY=xxxx
    python3 setup_bucket.py --bucket my-publish --domain pub.example.com [--cert-id cert-xxxx]

前置条件(控制台手动, 各一次性):
    1. DNS: 域名归属校验 TXT  _tos_verify.<域名子段>  (绑定时报错会给出具体主机记录)
    2. DNS: CNAME  <域名>  ->  <bucket>.tos-cn-beijing.volces.com
    3. TOS 控制台「安全设置」: 账号级与桶级「阻止公开访问」全部关闭
       —— 这是匿名访问的最大隐形杀手, 桶级和账号级是独立的两套开关!
    4. HTTPS 绑证书报 InvalidRole/Role must exist 时:
       主账号创建服务关联角色 CreateServiceLinkedRole(ServiceName=tos)
       并给 ServiceRoleForTOSAgent 挂上 SSLAccessTOSRolePolicy
"""
import argparse
import json
import os
import sys

try:
    import tos
    from tos.enum import ACLType, StatusType
    from tos.models2 import (BucketLifeCycleRule, BucketLifeCycleExpiration,
                             PutBucketWebsiteInput, WebsiteConfigurationIndexDocument,
                             CustomDomainRule)
except ImportError:
    sys.exit("缺依赖: pip install tos>=2.9.3")


def load_credentials():
    ak = os.environ.get("VOLC_ACCESSKEY")
    sk = os.environ.get("VOLC_SECRETKEY")
    if ak and sk:
        return ak, sk
    cfg_path = os.path.expanduser("~/.volcengine/config.json")
    if os.path.exists(cfg_path):
        cfg = json.load(open(cfg_path))
        p = cfg["profiles"][cfg["current"]]
        return p["access-key"], p["secret-key"]
    sys.exit("找不到凭证: 请设置 VOLC_ACCESSKEY/VOLC_SECRETKEY")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--domain", default="", help="自定义域名, 如 pub.example.com")
    ap.add_argument("--cert-id", default="", help="证书中心 InstanceId, 绑 HTTPS 用")
    ap.add_argument("--region", default="cn-beijing")
    ap.add_argument("--endpoint", default="")
    ap.add_argument("--cleanup-days", type=int, default=14)
    args = ap.parse_args()

    endpoint = args.endpoint or f"tos-{args.region}.volces.com"
    ak, sk = load_credentials()
    c = tos.TosClientV2(ak, sk, endpoint, region=args.region)

    # 1. 桶 + 公共读 ACL
    try:
        c.create_bucket(args.bucket, acl=ACLType.ACL_Public_Read)
        print(f"[ok] 桶已创建(公共读): {args.bucket}")
    except tos.exceptions.TosServerError as e:
        if "already" in str(e).lower():
            print(f"[ok] 桶已存在: {args.bucket}")
        else:
            raise

    # 2. 网站托管: index.html 兜底错误页(配合 p/<hash>/index.html 单文件站点)
    c.put_bucket_website(
        args.bucket,
        PutBucketWebsiteInput(
            index_document=WebsiteConfigurationIndexDocument(suffix="index.html"),
            error_document=WebsiteConfigurationIndexDocument(suffix="index.html"),
        ),
    )
    print("[ok] 网站托管: IndexDocument=index.html")

    # 3. 14 天生命周期自动清理 p/ 前缀 —— 「临时发布站」的核心
    c.put_bucket_lifecycle(
        args.bucket,
        [BucketLifeCycleRule(
            id="auto-cleanup",
            status=StatusType.Status_Enabled,
            prefix="p/",
            expiration=BucketLifeCycleExpiration(days=args.cleanup_days),
        )],
    )
    print(f"[ok] 生命周期: p/ 下对象 {args.cleanup_days} 天后自动清理")

    # 4. 桶策略: 匿名只读 p/* (对象 ACL 的双保险)
    policy = {
        "Statement": [{
            "Effect": "Allow",
            "Principal": ["*"],
            "Action": ["tos:GetObject"],
            "Resource": [f"trn:tos:::{args.bucket}/p/*"],
        }],
    }
    try:
        c.put_bucket_policy(args.bucket, json.dumps(policy))  # 必须传 JSON 字符串
        print("[ok] 桶策略: 匿名可读 p/*")
    except tos.exceptions.TosServerError as e:
        print(f"[warn] 桶策略失败({getattr(e, 'ec', '?')}), "
              "若控制台已开「上传对象ACL默认策略」也可公开访问")

    # 5. 自定义域名 + 可选 HTTPS
    if args.domain:
        try:
            if args.cert_id:
                c.put_bucket_custom_domain(args.bucket,
                                           CustomDomainRule(domain=args.domain,
                                                            cert_id=args.cert_id))
                print(f"[ok] 域名绑定+HTTPS: {args.domain} <- {args.cert_id}")
            else:
                c.put_bucket_custom_domain(args.bucket,
                                           CustomDomainRule(domain=args.domain))
                print(f"[ok] 域名绑定: {args.domain} (HTTPS 暂未绑定)")
        except tos.exceptions.TosServerError as e:
            if "VerifyDomainOwnership" in str(e):
                print("[hint] 域名归属校验: 先按报错提示加 TXT 记录 "
                      "(主机记录通常是 _tos_verify.<域名子段>) 再重跑")
            elif getattr(e, "ec", "") == "0002-00000203" or "Role must exist" in str(e):
                print("[hint] 跨服务授权: 主账号执行 CreateServiceLinkedRole(ServiceName=tos) "
                      "并给 ServiceRoleForTOSAgent 挂 SSLAccessTOSRolePolicy")
            else:
                raise
    print("[done] 基础设施就绪, 接下来用 publish.py 发布页面")


if __name__ == "__main__":
    main()
