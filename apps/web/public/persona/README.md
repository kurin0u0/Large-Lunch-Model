# AI 娘立绘素材（Web 应用，复制自原型）

本目录与 [原型素材目录](../../../../docs/02-design/frontend/prototype-opus/assets/ai-chan/) 内容相同。图片是从 [lmy414/ai-chan-sheets](https://github.com/lmy414/ai-chan-sheets) 的设定图裁切出来的，用于原型里的五位 AI 娘：

| 目录        | 角色                      | 来源设定图                     |
| ----------- | ------------------------- | ------------------------------ |
| `gpt/`      | GPT 娘（白龙娘）          | `设定图/02_GPT娘_白龙娘`       |
| `claude/`   | Claude 娘（橘发与菊花纹） | `设定图/11_Claude娘_Anthropic` |
| `gemini/`   | Gemini 娘                 | `设定图/10_Gemini娘`           |
| `grok/`     | Grok 娘（xAI）            | `设定图/09_Grok娘_xAI`         |
| `deepseek/` | DeepSeek 娘（鲸鱼娘）     | `设定图/03_DeepSeek娘_鲸鱼娘`  |

## 署名与许可

- 原始角色形象与设定：© ZipZipPipe（胖次狐），<https://space.bilibili.com/4168597>
- 设定图补全：© 2026 lmy414，[ai-chan-sheets](https://github.com/lmy414/ai-chan-sheets)，CC BY-NC-SA 4.0
- 本目录的改动：从「三视图·正面」和「表情拆分」裁切出单张图，正面全身去掉了白底，并缩小后转成 WebP。改动部分同样以 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode) 授权。

使用条件：**仅限非商业使用**，必须保留上面的署名，二次分发时须采用相同许可。上游仓库说明，它的许可只覆盖补全工作，原始角色的版权仍归 ZipZipPipe 所有。项目如果转为商用，或者要正式上线，需要先取得 ZipZipPipe 的授权。

## 文件

每位角色各有 6 张图（前 5 张与原型相同，`avatar.webp` 只在 Web 应用里有）：

- `full.webp`：正面全身，透明底，高 900px。用于首页和登录、注册、找回密码页。
- `idle.webp`：「自然微笑」半身像，白底，最长边 640px。表示待机状态。
- `thinking.webp`：「认真」半身像，表示正在思考。
- `speaking.webp`：「闭眼轻笑」半身像，表示正在说话。
- `error.webp`：「委屈」半身像，表示出错。
- `avatar.webp`：从 `idle.webp` 裁出的方形头像，112×112px，用于头像选择器、聊天卡片和手机端聊天头部的圆形小头像。
