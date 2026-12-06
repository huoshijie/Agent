# 写作依据

- 官方技能：https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/SKILL.md
- I2VA基础格式：https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/references/base-en.txt
- 时间段与连续性方法：https://github.com/LearnPrompt/awesome-seedance/blob/main/docs/templates/en/timeline-shot-script.md
- 已有效果基础：本仓库h3-lab001-v2的动作、可见性与原声写法；这是用户认为效果改善的测试，不等于本版8个新镜头已经验证。

本版始终是单首帧I2VA，不使用Ref2VA六字段，也不把首帧当作只提供人物身份的参考。每镜实际首帧由imagegen预先生成；英文提示词先建立该图开场状态，再按时间描述变化、反应与收尾。三字段声音中不重复完整台词，配乐统一N/A。S1副驾驶、S2机长、S3乘务员在本版保持身份；编号不保证跨片段声纹完全一致。

用户提供的中文教程用于理解，不照搬其中“描述必须中文”“格式正确就精确控制每秒”等绝对表述。雷雨夜航与通信异常是改编新增情节。
