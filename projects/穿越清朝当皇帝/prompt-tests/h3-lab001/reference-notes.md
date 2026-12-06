# 写作依据与本地适配

查阅日期：2026-12-06。以下是本项目的归纳和实际采用方式，不是对资料效果的独立验证，也没有安装全局技能。

## 官方h3-prompt-writing（本轮采用的规范）

- 技能说明：https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/SKILL.md
- 基础模式指南：https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/references/base-en.txt
- 当前模式为单首帧I2VA，采用开场参考指令以及integrated_multimodal_description、overall_soundscape、non_diegetic_music三个字段的顺序。
- 镜头描述与声音说明用英文；台词保留中文，使用明确的说话者ID与语言标签。
- 首帧就是0秒画面：保留开场构图与姿态，向后发展动作，不把它当作纯人物身份参考。
- 把故事意图落实成看得见、听得到的事件；用镜头开始、变化和反应组织单条素材。

## awesome-seedance（借鉴方法，不照搬接口）

- 时间轴模板：https://github.com/LearnPrompt/awesome-seedance/blob/main/docs/templates/en/timeline-shot-script.md
- 角色参考模板：https://github.com/LearnPrompt/awesome-seedance/blob/main/docs/templates/en/character-reference-lock.md
- 借鉴连续时间段、每段一个主要事件、状态交接、明确继承的脸/服装/道具。
- 使用H3的<Picture 1>标签，不直接照搬Seedance的@image1等引用符号。
- Seedance的“只继承身份、不继承姿态与构图”只适用于相应参考模式；不将此条照搬到H3首帧图生视频。
- Seedance案例表现不等于H3在相同提示词下的表现，时间遵循与跨模型效果需要本地验证。

## 本轮实验边界

三条独立8秒素材，同一首帧、1344×768、192帧、24FPS、FastH3四步、种子42；不拼成长片，不添加系统say配音或后期音效。A检查动作与音效，B增加指定中文广播，C进一步增加配乐。B与C的提示词除了配乐字段相同。

H3联合生成音画，改变声音描述也可能改变画面，即使种子相同也不保证画面逐帧一致。当前FastH3四步和INT8路径沿用既有部署，这轮不同时改采样参数；它与官方基座展示的差距不能只用提示词解释。

本轮动作和台词是为小说空难前奏设计的测试，不是原文引述。脚本生成成功与人工质量验收分开记录，不自动给生成画质或遵循度评分。

## v2：补齐第一镜头的共同反应

沿用相同首帧与8秒参数，按可见性安排动作：男主正脸承担明确惊恐，左侧邻座用部分可见头肩反应，后排仅安排被遮挡头部晃动与抬起。固定构图保留背景；将同一次颠簸、桌板震响、男主吸气和后排短促惊呼写入主时间轴。B/C广播延至4.5秒附近，给受惊反应留出时间。声音仍由H3原生生成，不引入后期配音。用户提供的中文docx用于理解和对照，未复制进Git；格式及英文描述仍以上述官方指南为准。
