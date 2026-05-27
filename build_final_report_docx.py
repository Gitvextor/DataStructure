from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


OUTPUT = "新能源物流车队协同调度系统项目报告_初稿.docx"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_table_borders(table, color="D9E2EC"):
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "6")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), color)


def set_table_width(table, width_dxa=9360):
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    tbl_w = tbl_pr.first_child_found_in("w:tblW")
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(width_dxa))
    tbl_w.set(qn("w:type"), "dxa")


def add_page_number(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("第 ")
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = "PAGE"
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char1)
    run._r.append(instr_text)
    run._r.append(fld_char2)
    p.add_run(" 页")


def configure_styles(doc):
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "宋体"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.line_spacing = 1.25
    normal.paragraph_format.space_after = Pt(6)

    for name, size, color, before, after in [
        ("Heading 1", 16, "1F4E79", 16, 8),
        ("Heading 2", 13, "1F4E79", 12, 6),
        ("Heading 3", 11.5, "24445C", 8, 4),
    ]:
        style = styles[name]
        style.font.name = "黑体"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True


def add_title(doc):
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(10)
    run = title.add_run("新能源物流车队协同调度系统项目报告")
    run.font.name = "黑体"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    run.font.size = Pt(22)
    run.font.bold = True
    run.font.color.rgb = RGBColor(31, 78, 121)

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(16)
    r = subtitle.add_run("数据结构课程大作业")
    r.font.name = "宋体"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    r.font.size = Pt(12)
    r.font.color.rgb = RGBColor(90, 90, 90)

    info = doc.add_table(rows=4, cols=2)
    info.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_width(info)
    set_table_borders(info, "B7C9DA")
    rows = [
        ("课程名称", "数据结构"),
        ("项目名称", "新能源物流车队协同调度"),
        ("小组成员", "【请填写小组成员姓名与分工】"),
        ("提交日期", "【请填写日期】"),
    ]
    for i, (k, v) in enumerate(rows):
        info.cell(i, 0).text = k
        info.cell(i, 1).text = v
        set_cell_shading(info.cell(i, 0), "EAF2F8")
        for cell in info.rows[i].cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_margins(cell)
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                for run in p.runs:
                    run.font.name = "宋体"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(10.5)

    doc.add_paragraph()


def add_para(doc, text):
    p = doc.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    return p


def add_bullets(doc, items):
    for item in items:
        p = doc.add_paragraph(style=None)
        p.style = doc.styles["Normal"]
        p.paragraph_format.left_indent = Cm(0.74)
        p.paragraph_format.first_line_indent = Cm(-0.32)
        p.add_run("• ").bold = True
        p.add_run(item)


def add_numbered(doc, items):
    for idx, item in enumerate(items, start=1):
        p = doc.add_paragraph(style=None)
        p.paragraph_format.left_indent = Cm(0.74)
        p.paragraph_format.first_line_indent = Cm(-0.38)
        p.add_run(f"{idx}. ").bold = True
        p.add_run(item)


def add_note(doc, text, title="说明"):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_width(table)
    set_table_borders(table, "B7C9DA")
    cell = table.cell(0, 0)
    set_cell_shading(cell, "F4F8FB")
    set_cell_margins(cell, top=140, bottom=140)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(f"{title}：")
    r.bold = True
    r.font.color.rgb = RGBColor(31, 78, 121)
    p.add_run(text)


def add_table(doc, headers, rows, widths=None):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_width(table)
    set_table_borders(table)
    hdr = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = h
        set_cell_shading(hdr[i], "DCEAF7")
        set_cell_margins(hdr[i])
        for p in hdr[i].paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(0)
            for run in p.runs:
                run.font.bold = True
                run.font.name = "黑体"
                run._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
                run.font.size = Pt(9.5)

    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            cells[i].text = str(value)
            set_cell_margins(cells[i])
            cells[i].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for p in cells[i].paragraphs:
                p.paragraph_format.space_after = Pt(0)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i != len(row) - 1 else WD_ALIGN_PARAGRAPH.LEFT
                for run in p.runs:
                    run.font.name = "宋体"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(9)
    if widths:
        for row in table.rows:
            for idx, width in enumerate(widths):
                row.cells[idx].width = Cm(width)
    doc.add_paragraph()
    return table


def add_placeholder(doc, owner, content):
    add_note(doc, f"【待 {owner} 补充】{content}", "待补充")


def build_doc():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(2.54)
    section.right_margin = Cm(2.54)
    section.header_distance = Cm(1.25)
    section.footer_distance = Cm(1.25)
    configure_styles(doc)
    add_page_number(section)

    add_title(doc)

    doc.add_heading("摘要", level=1)
    add_para(doc, "本项目围绕新能源物流车队在城市配送场景下的协同调度问题展开。系统以中央仓库为起点，配置有限数量的新能源物流车辆，在城市道路图结构上模拟任务动态出现、车辆路径规划、载重约束、电量约束、充电补能以及充电站负荷等因素。项目实现了多种动态调度策略，并引入 Gurobi 静态优化结果作为对比基准，以分析动态策略与上帝视角静态优化方案之间的差距。")
    add_para(doc, "系统最终形成了完整的仿真引擎和图形界面。用户可以通过界面设置车辆数、电量上限、载重上限、地图规模和调度策略，观察路网轨迹、动态推演动画、路况与电价变化，并通过策略评分分析和策略对比分析理解不同算法的表现。实验部分通过普通随机仿真和固定 scenario 对比仿真两类模式，验证系统在不同规模和补能压力下的运行效果。")
    add_para(doc, "关键词：新能源物流车；车辆调度；图结构；路径规划；动态任务；充电补能；Gurobi；可视化分析")

    doc.add_heading("第一章 绪论", level=1)
    doc.add_heading("1.1 项目背景", level=2)
    add_para(doc, "随着城市配送需求增加和新能源车辆普及，新能源物流车队调度问题逐渐成为具有现实意义的组合优化问题。与传统燃油车相比，新能源车辆受到电量上限、补能时间、充电站容量和分时电价等因素影响，其路径规划和任务分配不仅要考虑距离最短，还要考虑任务时效、车辆载重、剩余电量和补能策略。")
    add_para(doc, "本课程大作业要求基于图结构实现城市道路和寻路，并在动态任务环境下规划新能源车辆路径。因此，本项目将道路抽象为图，将仓库、道路节点和充电站作为图节点，将道路连接作为边，并在此基础上模拟车辆运行、任务生成和多策略调度过程。")

    doc.add_heading("1.2 问题描述", level=2)
    add_para(doc, "系统假设存在一个中央仓库和一支有限数量的新能源物流车队。城市中任务会随时间动态出现，每个任务包含生成时间、地点坐标、货物重量和截止时间。车辆从仓库装载货物后前往任务点完成配送，车辆受到电量上限和载重上限约束。当车辆当前电量不足以到达下一目标点或返回仓库时，需要寻找合适的充电站进行补能。")
    add_para(doc, "任务完成越早、行驶路径越短，系统收益越高；若任务超时或仿真结束时未完成，则产生惩罚。系统需要在动态任务不断出现的情况下，选择合适的调度策略，使车辆尽可能多地完成任务，同时降低行驶成本、补能成本和超时惩罚。")

    doc.add_heading("1.3 项目目标", level=2)
    add_bullets(doc, [
        "使用图结构表示城市道路网络，并支持车辆在图上的路径规划。",
        "模拟动态任务生成过程，体现任务随时间出现的调度环境。",
        "建立车辆电量、载重、行驶速度、单位距离能耗等约束。",
        "建立充电站补能、排队和负荷压力模型。",
        "实现多种动态调度策略，并支持不同规模实验。",
        "引入 Gurobi 静态优化结果，与动态调度策略进行对比分析。",
        "设计图形界面和可视化模块，展示仿真过程和实验结果。"
    ])

    doc.add_heading("1.4 报告结构", level=2)
    add_para(doc, "本文首先介绍系统总体架构，然后说明仿真模型设计和调度算法设计；随后给出实验设计、评价指标和实验结果分析；最后介绍图形界面与可视化模块，并总结项目完成情况、存在不足和后续改进方向。")

    doc.add_heading("第二章 系统总体设计", level=1)
    doc.add_heading("2.1 系统架构", level=2)
    add_para(doc, "系统整体由输入参数与场景文件、城市道路图与任务生成模块、车辆与充电站状态更新模块、调度策略模块、仿真引擎、评价指标计算模块和图形界面展示模块组成。仿真过程中，界面或实验脚本首先给出车辆参数、地图规模和策略选择；仿真引擎根据当前时间生成任务、更新车辆状态、调用调度策略并记录车辆轨迹；最终将任务完成情况、行驶距离、补能成本和惩罚项汇总为结果。")
    add_note(doc, "系统逻辑可以概括为：输入参数或 scenario 文件 → 城市道路图与任务生成 → 车辆/充电站状态更新 → 调度策略决策 → 仿真执行 → 评价指标计算 → GUI 可视化展示。")

    doc.add_heading("2.2 功能模块划分", level=2)
    add_table(doc, ["模块", "主要功能", "说明"], [
        ["城市路网模块", "道路图建模、节点与边维护、路径距离计算", "支撑图结构道路和寻路"],
        ["车辆模型模块", "维护车辆位置、电量、载重和状态", "体现新能源车辆约束"],
        ["任务生成模块", "生成动态任务或读取固定 scenario 任务", "支持普通仿真和公平对比"],
        ["充电站模块", "处理补能、排队、站点负荷和费用", "体现补能压力"],
        ["调度策略模块", "根据当前车辆和任务状态生成调度决策", "包含基础策略和进阶策略"],
        ["评价模块", "计算完成率、成本、惩罚和最终得分", "用于实验分析"],
        ["Gurobi 模块", "在任务全已知条件下求解静态优化方案", "作为静态基准"],
        ["GUI 模块", "参数输入、仿真启动、图表展示、动画展示", "用于交互和展示"]
    ], widths=[3.0, 5.2, 5.0])

    doc.add_heading("2.3 数据流设计", level=2)
    add_para(doc, "普通随机仿真由界面参数触发，仿真引擎根据随机种子和任务到达率动态生成任务。固定 scenario 仿真则读取预先生成的 JSON 文件，文件中固定了地图路径、任务列表、车辆数量、电量上限、载重上限和能耗参数。动态策略和 Gurobi 都可以基于同一份 scenario 输入运行，从而保证比较公平。")
    add_para(doc, "仿真结果以字典或 JSON 形式保存，包括任务完成数、失败数、未完成数、行驶距离、补能成本、延误惩罚、失败惩罚、车辆轨迹和任务结果列表。GUI 根据这些字段生成路网轨迹图、策略评分分析图和策略对比分析图。")

    doc.add_heading("第三章 仿真模型设计", level=1)
    doc.add_heading("3.1 城市道路图模型", level=2)
    add_para(doc, "项目使用图结构表示城市道路。图中的节点包括中央仓库、普通道路节点和充电站节点，边表示道路连接，边权表示道路距离或行驶代价。车辆在图上移动，路径规划基于图中节点之间的最短路径或距离计算完成。")
    add_para(doc, "这种建模方式符合数据结构课程中图结构的应用要求。与直接使用平面坐标距离相比，图结构能够表达道路连接关系、单行道路、路况差异和充电站位置等更复杂的城市交通约束。")

    doc.add_heading("3.2 车辆模型", level=2)
    add_para(doc, "每辆新能源物流车具有车辆编号、当前位置、当前电量、电量上限、当前载重、载重上限、行驶速度、单位距离能耗和车辆状态等属性。车辆状态包括空闲、行驶中、充电中等，用于决定车辆是否可以接受新的调度任务。")
    add_bullets(doc, [
        "电量约束：车辆执行任务或返回仓库前需要判断剩余电量是否足够。",
        "载重约束：车辆从仓库装货，当前载重不足时需要回仓补货。",
        "位置约束：车辆当前所在节点会影响到任务点、充电站和仓库的行驶距离。",
        "状态约束：只有空闲车辆才能参与当前时刻的任务分配。"
    ])

    doc.add_heading("3.3 任务模型", level=2)
    add_para(doc, "任务由任务编号、生成时间、位置坐标、货物重量、截止时间和服务时间组成。任务状态包括等待、执行中、完成和失败。普通仿真中，任务会按照随机过程在不同时间点生成；固定 scenario 中，任务列表已经提前确定，但动态策略仍只能在任务生成时间到达后看到该任务。")
    add_para(doc, "任务完成时间越早，系统获得的奖励越高；如果任务超过截止时间仍未完成，则被判定为失败。若仿真结束时任务仍未完成，也会在评分中作为未达成任务产生惩罚。")

    doc.add_heading("3.4 充电站模型", level=2)
    add_para(doc, "充电站设置在城市道路图的部分节点上。每个充电站具有位置、充电桩数量、充电速率、排队情况和站点类型等属性。当车辆电量不足以继续执行任务或返回仓库时，系统会为车辆选择最近或较优的充电站进行补能。")
    add_para(doc, "充电站模型体现了新能源车辆调度中的现实限制。车辆补能不仅会产生电费或换电费用，还可能由于排队和站点负荷导致时间损耗，进一步影响任务完成率和延误惩罚。")

    doc.add_heading("3.5 评分模型", level=2)
    add_para(doc, "系统从收益和惩罚两个角度评价调度策略。收益部分主要包括任务基础收益和提前完成奖励；惩罚部分包括行驶距离成本、补能成本、超时延误惩罚以及失败/未完成惩罚。")
    add_note(doc, "最终得分 = 任务基础收益 + 提前完成奖励 - 行驶距离成本 - 补能成本 - 超时延误惩罚 - 失败/未完成惩罚", "评分公式")
    add_para(doc, "该评分模型能够同时体现任务完成质量、路径长度、补能代价和时效性，避免只以完成任务数作为单一评价标准。")

    doc.add_heading("第四章 调度算法设计", level=1)
    doc.add_heading("4.1 最近任务优先策略 NEAREST", level=2)
    add_para(doc, "最近任务优先策略是一种基础贪心策略。当车辆处于空闲状态时，系统从当前等待任务中选择距离该车辆最近且满足约束的任务进行分配。该策略实现简单、运行速度快，并且通常能够降低局部行驶距离。")
    add_para(doc, "该策略的优点是决策开销小，适合实时动态场景；缺点是容易陷入局部最优，可能忽略任务重量、截止时间和后续任务分布。")

    doc.add_heading("4.2 最大重量优先策略 MAX_WEIGHT", level=2)
    add_para(doc, "最大重量优先策略优先选择货物重量较大的任务，以提高单次配送收益。该策略体现了对任务价值的关注，在任务重量差异较大时可能获得更高的任务基础收益。")
    add_para(doc, "该策略的不足在于可能忽略距离和时效因素。如果重量较大的任务距离较远，车辆可能消耗更多电量和时间，导致后续任务延误或失败。")

    doc.add_heading("4.3 遗憾值插入策略 REGRET", level=2)
    add_para(doc, "遗憾值策略通过比较任务当前最优选择和次优选择之间的差距，估计如果当前不处理该任务，未来可能造成的机会损失。系统优先处理遗憾值较高的任务，从而在一定程度上缓解简单贪心策略只关注当前最优的问题。")
    add_para(doc, "与 NEAREST 和 MAX_WEIGHT 相比，REGRET 对后续选择空间有更多考虑，但计算复杂度也更高。")

    doc.add_heading("4.4 元启发式策略 Meta_Heuristic", level=2)
    add_placeholder(doc, "负责元启发式算法的同学", "请补充元启发式算法的设计细节，例如遗传算法编码方式、适应度函数、选择/交叉/变异操作、参数设置、终止条件，以及该算法在项目中的输入输出格式。")

    doc.add_heading("4.5 超启发式策略 Hyper_Heuristic", level=2)
    add_placeholder(doc, "负责超启发式算法的同学", "请补充超启发式算法的设计细节，例如低层启发式集合、策略选择机制、反馈更新方式、适用场景，以及为何设置轻量对比场景来降低运行压力。")

    doc.add_heading("4.6 强化学习策略 RL_Agent", level=2)
    add_placeholder(doc, "负责强化学习算法的同学", "请补充强化学习算法的状态空间、动作空间、奖励函数、训练方法、模型使用方式和当前实验结果。如该模块为扩展尝试，也可说明接入情况和不足。")

    doc.add_heading("4.7 Gurobi 静态优化模型", level=2)
    add_placeholder(doc, "负责 Gurobi 的同学", "请补充静态优化模型，包括决策变量、目标函数、车辆容量约束、电量约束、时间窗约束、任务完成约束、充电约束和求解状态说明。需要特别区分 OPTIMAL 与 TIME_LIMIT 可行解。")

    doc.add_heading("第五章 实验设计", level=1)
    doc.add_heading("5.1 实验目标", level=2)
    add_bullets(doc, [
        "验证系统在 small、medium、large 三种规模下的仿真能力。",
        "比较不同动态调度策略在完成率、总成本和任务失败数等指标上的表现。",
        "分析低电量约束和补能压力对车辆调度效果的影响。",
        "将动态调度策略与 Gurobi 静态优化结果进行公平对比。",
        "通过图形界面展示调度过程和实验结果，提高实验结论的可解释性。"
    ])

    doc.add_heading("5.2 实验规模设置", level=2)
    add_table(doc, ["规模", "仿真时长", "默认车辆数", "标准场景任务数", "轻量场景任务数", "用途"], [
        ["small", "360 min", "5", "24", "9", "小规模功能验证"],
        ["medium", "720 min", "10", "45", "17", "中等规模策略比较"],
        ["large", "1440 min", "16", "72", "35", "大规模全天调度展示"]
    ], widths=[2.0, 2.4, 2.3, 2.5, 2.5, 3.3])

    doc.add_heading("5.3 标准对比场景与轻量对比场景", level=2)
    add_para(doc, "标准对比场景用于主实验和最终报告分析，任务数量较多，更能体现算法在复杂环境下的表现。轻量对比场景主要用于 Hyper_Heuristic 等计算量较大的算法展示，避免运行时间过长。虽然轻量场景任务数量较少，但所有参与对比的算法仍然使用完全相同的任务、地图和车辆参数，因此仍然保持公平性。")

    doc.add_heading("5.4 参数设置", level=2)
    add_table(doc, ["场景组", "small", "medium", "large", "说明"], [
        ["补能压力组", "vehicles=5, battery=6, capacity=260", "vehicles=10, battery=8, capacity=260", "vehicles=16, battery=16, capacity=260", "用于突出低电量下的补能压力"],
        ["现实基准组", "vehicles=5, battery=80, capacity=260", "vehicles=10, battery=80, capacity=260", "vehicles=16, battery=80, capacity=260", "用于模拟更接近实际续航的配置"]
    ], widths=[2.2, 3.5, 3.5, 3.5, 3.0])
    add_para(doc, "所有固定 scenario 统一使用 seed=42，地图文件为 lastMap/map_{scale}_fixed.json，单位距离能耗 consumption_rate=0.08。")

    doc.add_heading("5.5 公平性控制", level=2)
    add_para(doc, "为了保证动态策略与 Gurobi 对比公平，项目设计了统一 scenario 输入机制。每个 scenario 文件只保存输入，不保存算法输出。参与同一张对比图的结果必须满足 scenario_id、scale、map_path、num_vehicles、max_battery、max_capacity、consumption_rate 和 task_count 完全一致。")
    add_bullets(doc, [
        "固定地图，避免不同道路结构影响路径成本。",
        "固定任务列表，避免随机任务差异影响完成率。",
        "固定车辆参数，保证电量、载重和车辆数量一致。",
        "固定能耗参数，保证补能压力一致。",
        "固定随机种子，保证场景可复现。"
    ])

    doc.add_heading("5.6 评价指标", level=2)
    add_table(doc, ["指标", "含义", "分析作用"], [
        ["完成率", "完成任务数 / 总任务数", "衡量策略总体任务完成能力"],
        ["总成本或最终得分", "综合行驶、补能、延误和失败惩罚", "衡量综合调度效果"],
        ["总行驶距离", "车辆累计行驶距离", "分析路径规划和调度效率"],
        ["补能成本", "车辆充电或换电产生的费用", "分析新能源补能压力"],
        ["延误惩罚", "任务超时或延迟造成的惩罚", "分析时效表现"],
        ["失败/未完成数", "未能成功完成的任务数量", "分析资源不足或调度失效原因"],
        ["运行时间", "算法或求解器运行耗时", "分析算法效率和可用性"]
    ], widths=[2.6, 5.1, 5.3])

    doc.add_heading("5.7 可视化展示方式", level=2)
    add_para(doc, "实验结果通过 GUI 进行展示。普通随机仿真使用策略评分分析页面，展示当前策略的奖励和惩罚构成；固定 scenario 对比仿真使用策略对比分析页面，展示动态策略与 Gurobi 静态基准之间的差距。动态推演动画、路况与电价页面用于展示车辆运行过程、任务时序、充电站负荷和分时电价变化。")

    doc.add_heading("第六章 实验结果与分析", level=1)
    doc.add_heading("6.1 不同规模下的整体表现", level=2)
    add_placeholder(doc, "实验汇总负责人", "请补充 small、medium、large 三种规模下各策略完成率、总成本和失败任务数的汇总表，并分析规模增大后任务压力和成本变化。")

    doc.add_heading("6.2 不同动态策略对比", level=2)
    add_placeholder(doc, "各算法负责人共同补充", "请补充 NEAREST、MAX_WEIGHT、REGRET、Meta_Heuristic、Hyper_Heuristic、RL_Agent 等策略在相同场景下的对比结果。建议从完成率、总成本、补能成本和失败数四个角度分析。")

    doc.add_heading("6.3 补能压力影响分析", level=2)
    add_para(doc, "补能压力组通过降低车辆电量上限，使车辆更频繁地触发补能逻辑。理论上，电量上限降低会导致车辆可达范围缩小，前往充电站的次数增加，充电排队和补能时间也可能增加，从而影响任务完成率和延误情况。")
    add_placeholder(doc, "实验汇总负责人", "请补充低电量组与 battery=80 现实基准组的实验对比表，分析补能压力对完成率、补能成本和失败任务数的影响。")

    doc.add_heading("6.4 Gurobi 静态优化对比分析", level=2)
    add_para(doc, "Gurobi 静态优化模型假设某一时间段内的任务全部已知，因此具有动态策略不具备的上帝视角。理论上，在模型约束和目标函数完全一致且求解达到最优时，Gurobi 可作为静态全局优化基准。")
    add_para(doc, "需要注意的是，如果 Gurobi 求解状态为 TIME_LIMIT，则结果表示时间限制内得到的可行解，不一定是严格全局最优。因此，在报告分析中需要区分 OPTIMAL 和 TIME_LIMIT，避免将时间限制可行解直接表述为全局最优解。")
    add_placeholder(doc, "负责 Gurobi 的同学", "请补充 Gurobi 在各 scenario 下的求解状态、求解时间、完成率、目标函数值、gap 或 best bound，并与动态策略进行对比分析。")

    doc.add_heading("6.5 典型场景分析", level=2)
    add_para(doc, "建议选取 1 至 2 个典型场景进行深入分析。例如，light_large_v16_b16_c260_seed42 可用于说明轻量补能压力场景下不同策略的完成率差异；standard_large_v16_b16_c260_seed42 可用于说明标准大规模低电量场景下任务密度、补能压力和求解时间限制对结果的影响。")
    add_placeholder(doc, "实验汇总负责人", "请补充典型场景表格和文字分析，说明完成率、失败数、未完成数和总成本的主要差异来源。")

    doc.add_heading("6.6 可视化结果分析", level=2)
    add_para(doc, "可视化结果用于辅助解释实验数据。路网与轨迹图能够展示车辆路径和任务分布；动态推演动画能够展示任务随时间出现和车辆状态变化；策略评分分析能够展示单一策略最终得分来源；策略对比分析能够展示动态策略相对 Gurobi 的差距来源。通过这些可视化页面，实验分析不再停留于表格数据，而可以进一步解释调度策略表现差异的原因。")

    doc.add_heading("第七章 图形界面设计与可视化分析", level=1)
    doc.add_heading("7.1 UI 模块定位", level=2)
    add_para(doc, "图形界面模块用于连接底层仿真系统、动态调度算法和实验结果分析。界面不仅提供参数输入和仿真启动功能，还负责将车辆路径、任务完成情况、补能行为、路况变化、电价变化以及不同算法之间的对比结果进行可视化展示。")
    add_para(doc, "UI 设计的核心目标是降低系统使用门槛，使调度过程和实验结论更加直观，便于展示视频、课堂答辩和报告分析。")

    doc.add_heading("7.2 参数控制与仿真入口", level=2)
    add_para(doc, "界面左侧为仿真参数控制区，支持车辆数、电量上限、载重上限、地图规模、调度策略和 Gurobi 对比场景设置。普通随机仿真用于动态演示；标准对比场景和轻量对比场景用于公平算法对比。")

    doc.add_heading("7.3 路网与轨迹可视化", level=2)
    add_para(doc, "路网与轨迹页面展示城市道路图结构、仓库、充电站、任务点和车辆运行轨迹。通过该页面，用户可以观察车辆路径规划结果，也可以观察低电量情况下车辆是否前往充电站补能。")

    doc.add_heading("7.4 策略评分分析", level=2)
    add_para(doc, "在普通随机仿真模式下，界面显示策略评分分析页面。该页面将当前策略的最终得分拆分为任务基础收益、提前完成奖励、行驶距离扣分、补能花销扣分、超时延误扣分和失败/未完成扣分，使用户能够直观看到最终得分的来源。")

    doc.add_heading("7.5 策略对比分析", level=2)
    add_para(doc, "在固定 scenario 对比模式下，界面读取同一 scenario 对应的 Gurobi 结果，并与当前动态策略进行对比。系统只有在 scenario_id、地图、任务数量、车辆数、电量上限、载重上限和能耗参数完全一致时，才允许将两者绘制在同一张对比图中。")
    add_para(doc, "策略对比分析页面展示各项成本的逐项对照，并进一步给出当前策略相对 Gurobi 的差距来源。相比早期雷达图，这种图表更直观、更严谨，也更适合在报告和答辩中解释实验结论。")

    doc.add_heading("7.6 动态推演动画与路况电价展示", level=2)
    add_para(doc, "动态推演动画页面以 HTML 动态可视化形式展示车辆移动、任务生成、任务完成和补能行为。路况与电价页面展示道路拥堵、充电站负荷和分时电价变化，用于说明新能源物流车调度中的动态环境因素。")

    doc.add_heading("7.7 UI 开发问题与改进", level=2)
    add_para(doc, "在 UI 开发过程中，主要遇到普通随机仿真与 Gurobi 对比仿真逻辑混淆、Gurobi 输出字段不统一、早期图表可解释性不足等问题。最终通过 scenario 校验机制、Gurobi 结果规范化脚本和图表重构解决了这些问题，使界面能够更准确地展示仿真和实验结果。")

    doc.add_heading("第八章 项目总结与展望", level=1)
    doc.add_heading("8.1 项目完成情况", level=2)
    add_para(doc, "本项目完成了新能源物流车队协同调度仿真系统的主要功能，包括有限车辆、电量与载重约束、动态任务生成、任务收益与惩罚评分、电量不足补能、充电站负荷、多策略调度、三种规模仿真、Gurobi 静态优化对比以及图形界面展示。")

    doc.add_heading("8.2 项目亮点", level=2)
    add_bullets(doc, [
        "使用图结构表示城市道路，体现数据结构课程核心内容。",
        "同时考虑车辆电量、载重、补能和任务时间窗等约束。",
        "实现基础策略、进阶策略和 Gurobi 静态优化对比。",
        "设计固定 scenario 机制，提高算法对比公平性。",
        "提供图形界面、动态动画和多维结果分析，提高展示效果。"
    ])

    doc.add_heading("8.3 不足与改进方向", level=2)
    add_bullets(doc, [
        "Gurobi 在大规模场景中可能受到求解时间限制，部分结果为 TIME_LIMIT 可行解。",
        "部分进阶算法仍属于动态局部决策框架，尚未完全发挥全局优化能力。",
        "强化学习策略的训练稳定性和部署效果仍有进一步提升空间。",
        "充电站排队模型、真实交通模型和电价模型可以继续细化。",
        "UI 后续可以增加实验结果批量导出、更多交互筛选和结果复现实验入口。"
    ])

    doc.add_heading("8.4 小组分工与个人收获", level=2)
    add_placeholder(doc, "全体组员", "请补充小组成员分工，包括仿真引擎、基础策略、元启发/超启发、强化学习、Gurobi、UI 与报告整理等。")
    add_para(doc, "通过本次大作业，小组成员综合运用了图结构、路径规划、车辆调度、组合优化、可视化展示等知识。项目开发过程中，我们不仅实现了算法功能，也体会到实验设计、公平对比和结果解释的重要性。")

    doc.add_heading("参考文献", level=1)
    add_placeholder(doc, "全体组员", "请根据实际使用资料补充参考文献，例如 Gurobi 官方文档、强化学习库文档、车辆路径问题相关资料等。")

    doc.add_heading("附录", level=1)
    add_para(doc, "附录可放置核心参数表、scenario 文件说明、主要代码结构、运行方式和补充实验结果。")

    return doc


if __name__ == "__main__":
    document = build_doc()
    document.save(OUTPUT)
    print(OUTPUT)
