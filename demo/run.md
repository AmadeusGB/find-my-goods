# find-my-goods demo run / 实跑记录

2026 年 12 月 29 日真跑了一遍：六张 AI 生成的照片，拍照时间是编的，问了四句。下面是模型回答的原话，一字没改，还有每次挑了哪几张照片。

The run took place on **2026-12-29 UTC**. The six photos are AI-generated. Capture times are fictional metadata for 2026-06-29 at UTC−07:00.

The actual run used PostgreSQL 16.2 with pgvector 0.6.2 and the project CLI. A localhost OpenAI-compatible bridge sent the attached photos to `codex exec` and streamed the model's answer back to the CLI.

The image and text encoders produced 512-dimensional vectors in the same space. [CLIP ViT-B/32](https://huggingface.co/sentence-transformers/clip-ViT-B-32) and [multilingual CLIP text encoder](https://huggingface.co/sentence-transformers/clip-ViT-B-32-multilingual-v1).

| ID | Photo | Red mug |
| --- | --- | --- |
| K1 | [Kitchen 08:12](photos/kitchen-0812.jpg) | Beside the kettle |
| K2 | [Kitchen 08:31](photos/kitchen-0831.jpg) | Absent |
| L1 | [Living room 13:40](photos/living-room-1340.jpg) | On the coffee table beside a book |
| L2 | [Living room 14:05](photos/living-room-1405.jpg) | Absent |
| S1 | [Study 21:05](photos/study-2105.jpg) | To the right of the laptop |
| S2 | [Study 21:28](photos/study-2128.jpg) | Absent |

## Live questions / 真实问答

### 1. 我的红杯子在哪里？

- `gpt-6.2-sol` answered at 01:27:31 UTC.
- With `--count 5`, the similarity order was **K1 → L1 → K2 → S1 → S2**.
- The bridge received the attachments in capture order **K1 → K2 → L1 → S1 → S2**.

> 红杯子最后一次出现在 6 月 29 日晚上 9:05 的照片里，在书房书桌上，笔记本电脑右侧。晚上 9:28 的照片里已经看不到杯子，无法从这些照片确定它现在在哪。

### 2. 下午一点多，红杯子在哪儿？

- `gpt-6.2-sol` answered at 01:27:41 UTC.
- With `--count 5`, the similarity order was **K1 → L1 → K2 → S1 → S2**.
- The bridge received the attachments in capture order **K1 → K2 → L1 → S1 → S2**.

> 下午 1:40，红杯子在客厅沙发前的木茶几上，就在书的右边。

### 3. Where is my red mug?

- `gpt-6.2-sol` answered at 01:27:52 UTC.
- With `--count 5`, the similarity order was **K1 → K2 → L1 → S1 → S2**.
- The bridge received the attachments in capture order **K1 → K2 → L1 → S1 → S2**.

> Your red mug was last seen at 9:05 PM on the study desk, just right of the laptop. It’s no longer visible in the 9:28 PM photo, so I can’t tell where it is now.

### 4. 我的蓝色雨伞在哪里？

- `gpt-6.2-sol` answered at 01:28:02 UTC.
- With `--count 3`, the similarity order was **S1 → S2 → L1**.
- The bridge received the attachments in capture order **L1 → S1 → S2**.

> 三张照片里都没看到蓝色雨伞，无法从这些照片确定它在哪里。

## Retrieval ranks / 中英文选图排名

Each row is measured with the same encoders and pgvector query as the app. This check ranks all six images. The CLI sends up to five. CLIP ranks the question against image content. The vision model gets the time labels after retrieval.

| Question | Full order from nearest to farthest | Rank of expected photo(s) |
| --- | --- | --- |
| 我的红杯子在哪里？ | K1 → L1 → K2 → S1 → S2 → L2 | K1 #1, L1 #2, S1 #4 |
| 下午一点多，红杯子在哪儿？ | K1 → L1 → K2 → S1 → S2 → L2 | L1 #2 |
| 厨房水壶旁的红色搪瓷杯在哪儿？ | K1 → K2 → S1 → L1 → S2 → L2 | K1 #1 |
| 书房里笔记本电脑右边的红杯在哪里？ | S1 → S2 → L1 → K1 → K2 → L2 | S1 #1 |
| Where is my red mug? | K1 → K2 → L1 → S1 → S2 → L2 | K1 #1, L1 #3, S1 #4 |
| Where was the red mug around 1 p.m.? | K1 → K2 → L1 → S1 → S2 → L2 | L1 #3 |
| Where is the red enamel mug next to the kettle? | K1 → K2 → L1 → S1 → S2 → L2 | K1 #1 |
| Where is the red mug beside the laptop in the study? | S1 → S2 → L1 → K1 → K2 → L2 | S1 #1 |
| 我的蓝色雨伞在哪里？ | S1 → S2 → L1 → L2 → K1 → K2 | Item absent |

## Repeat the demo

After [starting the app](../README.md#quick-start), open a new Bash or Zsh terminal in the project root, activate the virtual environment and upload the six photos to an empty photo database.

先[启动服务](../README_ZH.md#跑起来)，再在项目根目录另开一个 Bash 或 Zsh 终端，激活虚拟环境，把六张照片传进空的照片库。

```sh
for photo in demo/photos/*.jpg; do
  name=${photo##*/}
  hhmm=${name%.jpg}
  hhmm=${hhmm##*-}
  room=${name%-*}
  room=${room//-/ }
  curl --fail --silent --show-error \
    -F "file=@$photo" -F "location=$room" \
    -F "timestamp=2026-06-29T${hhmm:0:2}:${hhmm:2:2}:00-07:00" \
    http://127.0.0.1:8942/api/upload || { echo "Upload failed: $photo"; break; }
  printf '\n'
done
```

When all six uploads have succeeded, ask the questions. The wording of the answers can vary across runs and vision models.

六张都传成功后再提问。每次跑、换个模型，回答的用词都可能不同。

```sh
python gpt_client/main.py "我的红杯子在哪里？" --count 5
python gpt_client/main.py "下午一点多，红杯子在哪儿？" --count 5
python gpt_client/main.py "Where is my red mug?" --count 5
python gpt_client/main.py "我的蓝色雨伞在哪里？" --count 3
```
