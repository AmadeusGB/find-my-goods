# find-my-goods

[English](README.md)

想不起东西放哪儿了，打字问一句，AI 翻家里摄像头拍的照片，告诉你在哪儿见过它、几点见过。

[![有人问“我的红杯子在哪里”。四张演示照片：厨房 08:12、客厅 13:40、书房 21:05 都有同一只红杯，书房 21:28 的照片里已看不到杯子。下面是模型的真实回答。](demo/hero-zh.webp)](demo/run.md)

## 跑起来

准备 Python 3.12 和带 Compose 插件的 Docker。在项目根目录用 Bash 或 Zsh 运行下面的命令。启动服务前，把 `.env.template` 复制成 `.env`，填入自己的 `OPENAI_API_KEY`，或按下文接入自己的看图模型。

```sh
python3.12 -m venv .venv
source .venv/bin/activate && python -m pip install -r requirements.txt
docker compose up -d --wait
python gpt_processing_server/main.py
```

首次启动会下载约 1.2 GB 的 CLIP 模型文件。看到 `Application startup complete` 后，另开一个终端，激活虚拟环境，再启动接在这台电脑上的摄像头。可以先试编号 `0`，在预览窗口里按 **q** 退出。默认拍 10 分钟，要拍久一点就加 `--duration`，单位是秒。

```sh
python camera_client/main.py --device 0 --mode photo --location "客厅"
```

有照片上传后，在已经激活虚拟环境的终端里提问。

```sh
python gpt_client/main.py "我的红杯子在哪里？" --count 3
```

没有摄像头也能[上传六张 AI 生成的演示照](demo/run.md#repeat-the-demo)。[实跑记录](demo/run.md)保留了模型的原话和中英文问题的选图排名。

## 它怎么找

1. `camera_client` 定时拍照，画面有动静时也会拍。新画面和上一张太像时会跳过。
2. `gpt_processing_server` 把照片存到本机，用 CLIP 给每张照片算出一串 512 个数字，就像给画面做一份便于查找的索引。拍摄时间、房间和这串数字存在 PostgreSQL 里。[图片编码模型](https://huggingface.co/sentence-transformers/clip-ViT-B-32)
3. `gpt_client` 发送文字问题。服务端用能理解多种语言的 CLIP 模型把问题也变成一串数字，挑出最接近的几张照片，再连同拍摄时间、房间和问题交给看图模型。[文字编码模型](https://huggingface.co/sentence-transformers/clip-ViT-B-32-multilingual-v1)

## 可调选项

| 选项 | 默认 | 用途 |
| --- | --- | --- |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | 看图模型的服务地址。 |
| `OPENAI_MODEL` | `gpt-6.2-sol` | 模型名称，见 [OpenAI 官方型号页](https://developers.openai.com/api/docs/models/gpt-6.2-sol)。 |
| `OPENAI_API_KEY` | 空 | 接 OpenAI 时填写。本地模型服务无需密钥时可留空。 |
| `DATABASE_URL` | 本机 `127.0.0.1:8941` 上的 Compose 数据库 | PostgreSQL 连接地址。见[数据库配置和升级](sql/README_ZH.md)。 |
| `--count` | 5 | 每次提问最多发几张照片，服务端把数值限制在 1 到 5 之间。 |

接本地模型时，服务需要支持 OpenAI 格式的 `/chat/completions`、Base64 图片和流式返回。程序会在配置的地址后加上 `/chat/completions`。

定时拍照、动静检测和录像的选项见[摄像头说明](camera_client/README.md)。可上传静态 JPEG、PNG 和 WebP，每张最多 10 MiB。请在 ISO 8601 拍照时间里带上时区偏移，省略时按 UTC 处理。

## 数据和局限

照片存在你自己的机器上。提问时，选出来的那几张、拍照时间、房间名和问题会发给你配置的看图模型服务。照片按原文件发出，自己上传的照片里要是带着拍摄地点这类附加信息，也会一起发出去。

应用默认只听本机的 `127.0.0.1:8942`，没有登录验证。请勿直接放到公网。

回答只依据拍到并选中的照片。小物件可能漏拍，相似画面可能被跳过，模型也可能看错。选图这一步只比画面和问题像不像，不看新旧，照片多了，最近的那张不一定会被选中。问题里提到的时间，由看图模型在选中的照片里对。

目前用文字提问。语音、库存统计、自动提醒和周报都还没做。

[郭斌的项目记录](https://guobin.wanliline.com/projects/find-my-goods/)解释了为什么只能回答“上次在哪里见过”，以及怎样核对照片和时间。

## 测试和协议

Compose 数据库启动后，安装测试依赖并运行：

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

测试会创建临时数据库，并用替身模拟两个模型。无需密钥、摄像头或下载模型。要换测试用数据库，可把 `TEST_DATABASE_URL` 指向带 pgvector、并允许创建数据库的 PostgreSQL 实例。

用 `docker compose down` 停数据库，命名数据卷会保留。代码采用 [MIT 协议](LICENSE)。
