#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tos-flash-publish · 一键发布
把一个 HTML 文件发布为 https://<域名>/p/<8位内容哈希>/index.html，
自带公共读 ACL，无需任何额外配置即可匿名访问。

用法:
    export VOLC_ACCESSKEY=AKLTxxxx
    export VOLC_SECRETKEY=xxxx
    python3 publish.py ./my-page.html

可选环境变量:
    TOS_BUCKET         桶名            (默认 page-denghao-online)
    TOS_REGION         区域            (默认 cn-beijing)
    TOS_ENDPOINT       端点            (默认 tos-cn-beijing.volces.com)
    TOS_CUSTOM_DOMAIN  自定义域名      (可选, 命中时额外输出该域名的访问地址)

安全约定:
    凭证只走环境变量或 ~/.volcengine/config.json, 本脚本不落盘、不打印任何密钥。
"""
import hashlib
import os
import sys

try:
    import tos
    from tos.enum import ACLType
except ImportError:
    sys.exit("缺依赖: pip install tos>=2.9.3")


def load_credentials():
    ak = os.environ.get("VOLC_ACCESSKEY")
    sk = os.environ.get("VOLC_SECRETKEY")
    if ak and sk:
        return ak, sk
    cfg_path = os.path.expanduser("~/.volcengine/config.json")
    if os.path.exists(cfg_path):
        import json
        cfg = json.load(open(cfg_path))
        p = cfg["profiles"][cfg["current"]]  # current 是字符串, profiles 是 dict
        return p["access-key"], p["secret-key"]
    sys.exit("找不到凭证: 请设置 VOLC_ACCESSKEY/VOLC_SECRETKEY 或 ~/.volcengine/config.json")


def main():
    if len(sys.argv) < 2:
        sys.exit("用法: python3 publish.py <html文件>")
    src = sys.argv[1]
    if not os.path.exists(src):
        sys.exit(f"文件不存在: {src}")

    bucket = os.environ.get("TOS_BUCKET", "page-denghao-online")
    region = os.environ.get("TOS_REGION", "cn-beijing")
    endpoint = os.environ.get("TOS_ENDPOINT", "tos-cn-beijing.volces.com")
    domain = os.environ.get("TOS_CUSTOM_DOMAIN", "page.denghao.online")

    # 文件内容决定哈希 -> 同内容重复发布得到同一路径, 天然幂等
    with open(src, "rb") as f:
        body = f.read()
    h = hashlib.sha256(body).hexdigest()[:8]
    key = f"p/{h}/index.html"

    ak, sk = load_credentials()
    client = tos.TosClientV2(ak, sk, endpoint, region=region)

    client.put_object(
        bucket=bucket,
        key=key,
        content=body.decode("utf-8") if isinstance(body, bytes) else body,
        content_type="text/html; charset=utf-8",   # 浏览器预览而不是下载
        acl=ACLType.ACL_Public_Read,               # 必须 ACLType 枚举, 字符串会报 invalid acl type
        cache_control="public, max-age=300",
    )

    print(f"[ok] 已发布: {key}")
    if domain:
        print(f"[ok] 访问: https://{domain}/{key}")
    print(f"[ok] 桶端点: https://{bucket}.tos-{region}.volces.com/{key}")


if __name__ == "__main__":
    main()
