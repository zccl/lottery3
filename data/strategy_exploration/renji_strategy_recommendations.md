# 体彩任九规则与高收益玩法回测探索

## 回测口径

- 数据：`data/renji_recent5_combined.csv`，共 909 期、12726 场。
- 玩法：从14场中选择9到14场；每个9场组合按所选胜平负展开，每注2元。
- 命中：所展开的某注9场全部命中即中奖；`*`/`-` 等特殊赛果按任意已选结果均命中处理。
- 收益：主指标使用“稀释后收益”，即把本策略新增投注和新增中奖注数纳入奖池近似重算，避免大复式虚高。
- 筛选：策略至少下注 30 期，且稀释后ROI>1、稀释后利润>0，才进入高收益候选。

## 数据概览

- 任九单注奖金：中位数 3600 元，均值 23089 元，最大 1677837 元。
- 特殊/取消赛果场次：87 场。
- 搜索策略数：76192；符合高收益条件：29697；训练段与近两年验证段均为正收益的稳健候选：11751。

## 推荐优先级

1. `draw_prob|n12|draw_cover:0.28|avg_fav_odds_ge_1.75|budget:1000`：下注 79 期，稀释ROI 9.133，利润 441032 元，训练段ROI 6.472，近两年ROI 15.457，平均单期成本 686 元。
2. `high_entropy|n12|draw_cover:0.28|avg_fav_odds_ge_1.75|budget:1000`：下注 80 期，稀释ROI 9.005，利润 440262 元，训练段ROI 6.472，近两年ROI 14.749，平均单期成本 688 元。
3. `draw_prob|n12|draw_cover:0.28|open_count_ge_6|budget:1000`：下注 93 期，稀释ROI 8.012，利润 435010 元，训练段ROI 5.775，近两年ROI 12.984，平均单期成本 667 元。
4. `high_entropy|n12|draw_cover:0.28|open_count_ge_6|budget:1000`：下注 94 期，稀释ROI 7.914，利润 434240 元，训练段ROI 5.775，近两年ROI 12.485，平均单期成本 668 元。
5. `away_prob|n10|single_rank:1|prev5_prize_ge_5000|budget:none`：下注 672 期，稀释ROI 5.677，利润 62860 元，训练段ROI 2.659，近两年ROI 12.093，平均单期成本 20 元。
6. `away_prob|n10|single_rank:1|avg_fav_odds_ge_1.75|budget:none`：下注 758 期，稀释ROI 5.168，利润 63193 元，训练段ROI 2.404，近两年ROI 11.359，平均单期成本 20 元。
7. `high_entropy|n10|single_rank:1|avg_fav_odds_ge_1.75|budget:none`：下注 758 期，稀释ROI 4.592，利润 54460 元，训练段ROI 1.615，近两年ROI 11.260，平均单期成本 20 元。
8. `hard_fav_odds|n10|single_rank:1|avg_fav_odds_ge_1.75|budget:none`：下注 758 期，稀释ROI 4.573，利润 54171 元，训练段ROI 1.587，近两年ROI 11.260，平均单期成本 20 元。
9. `draw_prob|n10|single_rank:1|draw_top2_ge_8|budget:none`：下注 762 期，稀释ROI 4.714，利润 56599 元，训练段ROI 1.833，近两年ROI 11.255，平均单期成本 20 元。
10. `hard_fav_odds|n10|single_rank:1|draw_top2_ge_8|budget:none`：下注 762 期，稀释ROI 4.645，利润 55543 元，训练段ROI 1.733，近两年ROI 11.255，平均单期成本 20 元。
11. `high_entropy|n10|single_rank:1|draw_top2_ge_8|budget:none`：下注 762 期，稀释ROI 4.645，利润 55543 元，训练段ROI 1.733，近两年ROI 11.255，平均单期成本 20 元。
12. `draw_prob|n10|single_rank:1|avg_fav_odds_ge_1.75|budget:none`：下注 758 期，稀释ROI 4.647，利润 55283 元，训练段ROI 1.718，近两年ROI 11.206，平均单期成本 20 元。

## 全样本ROI最高候选

1. `middle_fav_1.95|n9|threshold_double:2.0_0.1|prev5_winners_le_10000|budget:200` | 期数 364 | 命中率 0.044 | 稀释ROI 11.607 | 稀释利润 149301 | 最大回撤 3309
2. `middle_fav_1.95|n9|threshold_double:2.0_0.16|prev5_winners_le_10000|budget:200` | 期数 364 | 命中率 0.044 | 稀释ROI 11.470 | 稀释利润 149133 | 最大回撤 3349
3. `draw_prob|n12|draw_cover:0.28|avg_fav_odds_ge_1.75|budget:1000` | 期数 79 | 命中率 0.152 | 稀释ROI 9.133 | 稀释利润 441032 | 最大回撤 20319
4. `high_entropy|n12|draw_cover:0.28|avg_fav_odds_ge_1.75|budget:1000` | 期数 80 | 命中率 0.150 | 稀释ROI 9.005 | 稀释利润 440262 | 最大回撤 20319
5. `hard_fav_odds|n12|draw_cover:0.28|avg_fav_odds_ge_1.75|budget:1000` | 期数 79 | 命中率 0.152 | 稀释ROI 8.730 | 稀释利润 419202 | 最大回撤 20319
6. `draw_prob|n12|draw_cover:0.28|open_count_ge_6|budget:1000` | 期数 93 | 命中率 0.151 | 稀释ROI 8.012 | 稀释利润 435010 | 最大回撤 26289
7. `high_entropy|n12|draw_cover:0.28|open_count_ge_6|budget:1000` | 期数 94 | 命中率 0.149 | 稀释ROI 7.914 | 稀释利润 434240 | 最大回撤 26289
8. `hard_fav_odds|n10|threshold_double:1.8_0.1|prev5_winners_le_10000|budget:1000` | 期数 92 | 命中率 0.087 | 稀释ROI 7.743 | 稀释利润 361322 | 最大回撤 26197
9. `hard_fav_odds|n10|threshold_double:1.8_0.16|prev5_winners_le_10000|budget:1000` | 期数 92 | 命中率 0.087 | 稀释ROI 7.743 | 稀释利润 361322 | 最大回撤 26197
10. `hard_fav_odds|n10|threshold_double:1.8_0.22|prev5_winners_le_10000|budget:1000` | 期数 92 | 命中率 0.087 | 稀释ROI 7.743 | 稀释利润 361322 | 最大回撤 26197
11. `high_entropy|n10|threshold_double:1.8_0.1|prev5_winners_le_10000|budget:1000` | 期数 92 | 命中率 0.087 | 稀释ROI 7.743 | 稀释利润 361322 | 最大回撤 26197
12. `high_entropy|n10|threshold_double:1.8_0.16|prev5_winners_le_10000|budget:1000` | 期数 92 | 命中率 0.087 | 稀释ROI 7.743 | 稀释利润 361322 | 最大回撤 26197
13. `high_entropy|n10|threshold_double:1.8_0.22|prev5_winners_le_10000|budget:1000` | 期数 92 | 命中率 0.087 | 稀释ROI 7.743 | 稀释利润 361322 | 最大回撤 26197
14. `hard_fav_odds|n12|draw_cover:0.28|open_count_ge_6|budget:1000` | 期数 93 | 命中率 0.151 | 稀释ROI 7.660 | 稀释利润 413180 | 最大回撤 26289
15. `draw_prob|n10|threshold_double:1.8_0.1|prev5_winners_le_10000|budget:1000` | 期数 93 | 命中率 0.086 | 稀释ROI 7.616 | 稀释利润 360426 | 最大回撤 27093
16. `draw_prob|n10|threshold_double:1.8_0.16|prev5_winners_le_10000|budget:1000` | 期数 93 | 命中率 0.086 | 稀释ROI 7.616 | 稀释利润 360426 | 最大回撤 27093
17. `draw_prob|n10|threshold_double:1.8_0.22|prev5_winners_le_10000|budget:1000` | 期数 93 | 命中率 0.086 | 稀释ROI 7.616 | 稀释利润 360426 | 最大回撤 27093
18. `middle_fav_1.95|n9|double_hard:3|prev5_winners_le_10000|budget:none` | 期数 375 | 命中率 0.027 | 稀释ROI 7.484 | 稀释利润 38905 | 最大回撤 1904
19. `draw_prob|n12|draw_cover:0.28|prev5_prize_ge_5000|budget:1000` | 期数 101 | 命中率 0.139 | 稀释ROI 7.456 | 稀释利润 429620 | 最大回撤 23487
20. `middle_fav_1.95|n9|threshold_double:2.0_0.1|prev5_prize_ge_12000|budget:200` | 期数 466 | 命中率 0.034 | 稀释ROI 7.425 | 稀释利润 118032 | 最大回撤 3574

## 玩法解释

- `selector` 表示先选哪几场：`easy_*` 偏热门稳胆，`hard_*` 偏赔率开放场，`draw_prob` 偏平局权重，`middle_fav_x` 偏中等难度。
- `n9` 到 `n14` 表示选入场次数；超过9场会自动展开所有任选9组合，成本随之上升。
- `single_rank:1/2/3` 分别只买赔率第一低/第二低/第三低结果；`double_hard:k` 给最难的k场双选；`triple_hard_double_next:a_b` 给最难a场全包、接下来b场双选。
- `filter` 是只在特定期次下注，例如赛程整体更开放、近5期奖金更高、平局进入前二概率较多等。

## 风险与结论

- 任九是浮动奖池彩票，历史正收益不代表未来可复制；策略越复杂，越可能过拟合。
- 稀释奖金仍是近似：真实奖池还受奖池滚存、调节基金、投注截止后市场变化影响。
- 当前脚本已经穷举了内置的选择器、覆盖方式、预算和期次过滤组合；没有进入上述列表的玩法，在本轮定义的搜索空间内未满足高收益条件。
