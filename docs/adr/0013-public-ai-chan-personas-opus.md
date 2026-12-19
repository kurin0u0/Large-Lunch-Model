# ADR 0013 · 看板娘改用公开 AI 娘形象，五位可选

**状态** 已采纳（2026-12-19，Opus）。本 ADR 取代 [ADR 0008](0008-original-mascot-persona-opus.md)。

**背景** v0.3 的看板娘是原创的「小午」，原型里只有 SVG 占位稿，正式立绘还没有来源。Owner 决定改用公开的 AI 娘设定 [lmy414/ai-chan-sheets](https://github.com/lmy414/ai-chan-sheets)，并先上 GPT、Claude、Gemini、Grok、DeepSeek 五位。这个仓库是对 ZipZipPipe（胖次狐）原作的设定图补全，补全部分用 CC BY-NC-SA 4.0 授权；原始角色的版权仍归 ZipZipPipe，仓库许可不代替原作者的授权。

**选项** 继续用原创小午，正式立绘另行约稿；使用 ai-chan-sheets 的形象（非商业，需要署名）；等取得 ZipZipPipe 书面授权后再用。

**决定** 使用 ai-chan-sheets 中由 ZipZipPipe 原作的五套形象：02 GPT 娘（白龙娘）、11 Claude 娘、10 Gemini 娘、09 Grok 娘、03 DeepSeek 娘（鲸鱼娘）。作者或授权不明的条目（12 到 14 号等）不用。

- 素材：从「三视图·正面」裁出全身像并抠成透明底；从「表情拆分」裁出 4 张半身像，对应 idle（自然微笑）、thinking（认真）、speaking（闭眼轻笑）、error（委屈）。
- 存放：原型放在 `prototype-opus/assets/ai-chan/<agent>/`，实现时放在 `public/persona/<agent>/`，目录里附 README 写明署名、改动和许可。
- 署名：页脚（桌面）和「我的」页面显示署名。
- 选择：用户可以选其中一位，选择存在本机。组件接口改为 `<Mascot agent state kind>`。

**后果**
- 有了现成的高质量立绘，用户也更容易认出角色。
- 只能非商业使用；我们改动后的素材也必须以 CC BY-NC-SA 4.0 发布。
- 加广告、收费，或者正式公开上线之前，需要先取得 ZipZipPipe 的书面授权，否则就换回自有形象。因为组件接口和素材目录结构保持不变，换形象只需替换素材包。
- 原创小午及其 SVG 不再使用。
