---
name: bilibili-transcribe
description: 将 B 站 UP 主视频链接或 BV 号转成中文时间轴文稿。适用于字幕获取、无字幕语音识别、旧 Cookie 失效和音源 403 排查。
---

从链接提取 BV 号和 p 分 P 编号，默认 P1。仅处理指定视频或清单，整位 UP 主的范围不清时先处理明确给出的链接。忽略分享追踪参数。

在可写的工作目录执行，将脚本路径替换成此技能目录下的绝对路径。使用已有 Python 环境，缺少依赖时在虚拟环境安装 av、numpy、faster-whisper。首次使用 small 需下载模型。已有 CTranslate2 模型时传含 model.bin 的目录。

    python scripts/transcribe.py BVxxxxxxxxxx --page 1 --out transcripts --model small

- 可选追加 --cookies 本机文件路径，使用已授权的本站 Netscape 文件。只读检查登录，有中文字幕时优先使用。避免在聊天、日志或版本库保存凭据、签名链接和原始媒体。
- 无登录时直接尝试公开音频。No active login 表示文件未登录，浏览器仍可能在线。需要更新时使用本机已有的可信导出工具，仅导出 bilibili.com 域到仓库外，勿选全部站点。需要本人登录时交给用户。禁止绕过付费和访问限制。
- 主源 403 后等待备用源结果。脚本检查分 P 时长和解码时长，拒绝试看。若所有源失败，报告具体阶段，保留已有稿件。多条按顺序执行，遇到频率限制暂停。
- 交付同名 TXT 和 JSON，说明来源和分 P。检查首尾、长空白及重复段。tail-review-needed 时回听末段，字幕截断可不带 Cookie 另选输出目录重跑。tail-ok 仅说明结尾接近标称时长。机器稿中的人名、金额、否定词须复核，校订另存。
