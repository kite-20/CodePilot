# 设备借出状态

READY 状态接到 take 才进入 OUT，OUT 接到 back 回到 READY。BROKEN 不响应任何动作。未知动作和重复动作保持现状。状态和动作非空。
