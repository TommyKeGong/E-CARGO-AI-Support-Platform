# E-CARGO MCP：基础理论资料扩充计划（2026-12-30）

## 结论 / 本轮实际完成

核查了 27 个公开 DOI 注册元数据记录，按理论价值、知识缺口和申请成本选了
25 个不同作品/作品家族的审查候选（见 [CSV](foundation-candidates-20261230.csv)）。
其中 7 个基础理论、11 个方法、7 个应用；相较 M10 的六篇论文和一本书，
新增 18 个不同候选。25 个条目全部拿到了 Crossref 确切 DOI 记录。
未下载或读取任何 PDF 原文、没有新许可/授权、没有调模型、没有改服务器。
只保存 DOI、书目、许可元数据与自行拟定的审查方向。

**真正的瓶颈是基础理论的可发布证据，不是应用论文数量或服务器性能。**
目前 6 个条目可进入元数据审查（其中 5 个沿用 M10，一个新候选）；19 个 HOLD。
6 个可审查条目都是应用研究；18 项基础理论或方法文献无一已取得可外发的确切
版次与段落许可。这里只讨论资格审查，不能当成法律意见或已获发布权限。

| 状态 | 数量 | 后续 |
|---|---:|---|
| ELIGIBLE_METADATA_REVIEW | 6 | 核对实际版次、许可、独立段落及批准范围 |
| HOLD_STANDARD_LICENSE | 11 | IEEE 登记一般版权/许可或另加挖掘政策，不自动转发 |
| HOLD_TDM_ONLY | 3 | 只有 TDM / STM 挖掘政策，未观察到可复用段落许可 |
| HOLD_LICENSE_UNVERIFIED | 3 | 无确切文章开放许可；公共页面不等于许可 |
| HOLD_PREPRINT_IDENTITY | 1 | 核实版本、正式发表关联及具体许可 |
| HOLD_EDITION_MISMATCH | 1 | M10 Offload 版次差异，不能替换历史文件 |

以上数字来自本轮 CSV，不代表能够检索的正文、已授权文档数量或答案正确率。
27 个已核查记录另外两项未入首批：2020 年
[GRA with Busyness Degree and Cooperation and Conflict Factors](https://doi.org/10.1109/SMC42975.2020.9283013)
与 2026 年
[Weighted GRA Based on Three-Way Conflict Analysis](https://doi.org/10.1109/TCYB.2025.3623995)；
它们的 Crossref 登记为 IEEE 一般许可/挖掘政策，保留为第二批方法候选，而非
为了凑数重复建设现有 workload/conflict 主题。

## 基础理论优先次序与预计缺口

1. [2021 年朱教授专著](https://onlinelibrary.wiley.com/doi/book/10.1002/9781119693123)，尤其
   [RBC](https://doi.org/10.1002/9781119693123.ch3)、
   [E-CARGO](https://doi.org/10.1002/9781119693123.ch4)、
   [GRA](https://doi.org/10.1002/9781119693123.ch5)、
   [GRA+](https://doi.org/10.1002/9781119693123.ch6)：同一作品家族，不计成四篇独立论文。
2. [2026 最新综述：A Survey of E-CARGO/RBC Research](https://doi.org/10.1109/TSMC.2026.3735720)
   （Zhou、Meng、Zhu，2026 年 11 月，IEEE TSMC Systems 56(11)，6244–6261）。
   [Crossref 主记录](https://api.crossref.org/works/10.1109/tsmc.2026.3735720)
   含补充材料 DOI，但补充材料不计独立论文。这是当前最优先的文献导航候选，不是许可。
3. [2024 Research Guide](https://doi.org/10.1109/MSMC.2024.3377181)、
   [2025 Foundations](https://doi.org/10.1109/E-CARGO65996.2025.11139349)、
   [2006 RBC kernel](https://doi.org/10.1109/TSMCC.2006.875726)、
   [2015 十年回顾](https://doi.org/10.1109/MSMC.2015.2460612)。
   优先拟审 RBC 与 E-CARGO 区别、六组件以及角色的语义，不根据标题直接作形式定义。
4. [2012 GRA](https://doi.org/10.1109/TSMCA.2011.2170414)、
   [2023 GRA+](https://doi.org/10.1109/TSMC.2022.3199096)、
   [2020 GMRA conflicting roles/agents](https://www.ieee-jas.net/en/article/doi/10.1109/JAS.2020.1003354)。
   优先拟审普通 GRA 与 GMRA 的角色容量/资格约束、GRA+ 范围、冲突等定义，避免
   从特定车辆/员工案例推出普遍结论。
5. 按 CSV 余下的方法文献核对 workload/busyness、耦合角色、树结构任务、uncertainty、
   preference 与 qualification 的差别。应用研究负责例证，不能替代基础定义。

作者及机构导航：[Nipissing 教授资料](https://www.nipissingu.ca/users/haibin-zhu)、
[作者校方主页/出版物目录](https://uts.nipissingu.ca/haibinz/)、
[RBC 公开概要](https://uts.nipissingu.ca/haibinz/RBCSynopsis.htm)、
[NJIT 2012 GRA 书目](https://researchwith.njit.edu/en/publications/group-role-assignment-via-a-kuhn-munkres-algorithm-based-solution/)。
以上全部仅作书目及核对入口。作者主页、公开免费 PDF、登录可访问教材、开放获取标签、
一般出版协议、TDM 许可均不能单独确认确切段落有权交给外部 AI。

### 新增有限开放候选、近重复及版本问题

- [Ride-sharing 2021](https://onlinelibrary.wiley.com/doi/10.1155/2021/2438972)
  的[精确 Crossref 登记](https://api.crossref.org/works/10.1155/2021/2438972)表示 VOR
  CC BY 4.0；出版社将其标为 OA，但本轮未从网页直接定位到许可文本，未获取 PDF。
  这是新增的一个应用审查候选，仍要检查版次、撤稿/修订记录、真实 PDF 许可声明及段落。
  Crossref 未返回 update-to 不证明不存在更正或其他状态变化。
- [2024 Team Multi-Role Assignment with Role Dependency v1](https://doi.org/10.36227/techrxiv.170779929.97122911/v1)
  的 DOI 记录类型为 posted-content，CC BY 4.0 对 content-version 登记为 unspecified；
  [作者 ORCID](https://orcid.org/0009-0006-0689-5708)有此发布条目，但本轮没有核对
  精确仓储 PDF 或正式版本，保持 HOLD。另一个同标题流通稿不能当作独立证据。
- [2020 GMAC](https://www.ieee-jas.net/en/article/doi/10.1109/JAS.2020.1003354) 出版方
  有正文链接，但 DOI 登记无许可；[期刊作者指南](https://www.ieee-jas.net/news/Information%20for%20Authors.htm)
  讨论版权转让，不能用现在的期刊政策推断 2020 版可复用，保持 HOLD。
- [Balance Preferences with Performance](https://doi.org/10.1109/TCYB.2017.2715560)
  的登记是 IEEE OAPA 协议入口，不是准确 CC BY 条目；[PubMed](https://pubmed.ncbi.nlm.nih.gov/28829324/)
  能确认书目，不确认转载许可。
- 原 M10 [Offload](https://www.mdpi.com/2079-9292/13/2/313/notes) 31 页历史更新版与
  当前 32 页显示不一致继续 HOLD；当前 PDF bytes 没有核查。
- M10 四个专著章节、2026 综述补充材料、出版社纸本/电子书不同 ISBN、作者存档与
  出版者版本、Online First 与正式刊期均不得按不同作品增加计数。本轮没有对书目
  相近的论文作全文去重，若版本关系未确认，下一轮必须核实。

## 为什么现有实际两段 QA 不够

已完成的本机 Qwen3 4B 两篇、两段已批准局部证据的试运行，仅证明在给定的小型
授权集合中闭环能产生答案/拒答。不足以覆盖独立理论定义；且原本地许可不是
跨宿主外发许可。不重新调用模型、不将真实片段加入本轮发布候选或重新解释已授权范围。

已有冻结的[基础覆盖审计](../../docs/mcp-foundation-coverage.zh.md)揭示：
5 篇应用文献/315 证据片段可以支持简要介绍，但 P02 GRA 与 GMRA 的三项预设证据
只有 2/3 存在于池中，缺少一般 GRA 的单角色限制；任何真实检索 top-5 或 final-3
均未完整支持所有比较项。P09 的跨项目排程/培训 qualification 对照按原金标最低需
5 段，而输出预算仅 3 段。后验语义支持并非人工专家金标，既不能以模型表现替代
证据完整性，也不能将这些数字重新解释成生成准确率。新文献不能自动解决这些问题，
须按版次和具体段落实测。

## 实施路径 / 请老师只审关键材料

1. **最小基础知识集优先**：为下面问题各拟独立文字、短证据和具体来源定位：
   RBC 与 E-CARGO 的区别；E/C/A/R/G/O 的各自作用及 agent/role/group 区别；
   GRA 与 GMRA 的约束差异；qualification 与 preference、workload 的区别；
   GRA+ 中冲突或耦合的额外条件。以排名 1–9 为理论定位，而非自动收录。
2. **优先申请确切有限许可**：先辨认原作者能否独立授权（出版合同可能另有限制），
   询问或准备一份由教授核对、独立撰写并明确用途授权的术语表，避免从受限书籍复制。
   可由适用的真实权利方授权特定版次/短段，以及是否允许本地阅读、向经过授权的
   外部 AI 处理者提供、向跨账户用户提供等用途。此处只是行动建议，未联系任何人。
3. **实际入库**：确认具体版次、许可/署名、来源 URL、SHA-256、物理页与页内范围、
   片段内容及隐含第三方材料。分离书目审批、实际文本、来源角色、用户/组授权、
   external_transfer 和明确 operator grant。利用现有管理 CLI 的 inspect → plan →
   reviewed digest → apply；拒绝未知身份、版次变化、撤回后的旧 ID。没有独立
   external-transfer 权限，只有本地展示不允许转给宿主。
4. **可复验产品验收**：独立冻结上述五类非公式问题（每类 2–3 问，另有未命中、
   误用前提与撤回对照）；专家先核对答案要点和允许的源证据，再盲测普通检索与
   增补基础集；固定预算和模型，比较必要证据完整召回、引用定位及错误前提处理。
   先验证检索，不因应用文献数量增加或模型流畅度上升宣称问答提升。后续真实
   宿主验证必须另外得到明确用途批准。没有充分证据则明确缺口，不让模型补齐。

这是一份资料/实测设计，不改变 MCP 协议、现有本地授权、线上网站、源文件或数据库。
