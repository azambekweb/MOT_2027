"""Import single-, multiple-, and matching-answer questions from a Word document."""
import re

from docx import Document


def _clean(value):
    return re.sub(r"\s+", " ", (value or "").replace("\n", " ")).strip()


def _number_label(value):
    match = re.fullmatch(r"(\d+)[.)]?", _clean(value))
    return int(match.group(1)) if match else None


def _option_label(value):
    match = re.fullmatch(r"([A-Da-d])[).]?", _clean(value))
    return match.group(1).upper() + ")" if match else None


def _parse_table_layout(document):
    questions = []

    for table in document.tables:
        column_count = len(table.columns)

        if column_count == 2:
            current = None
            for row in table.rows:
                cells = [_clean(cell.text) for cell in row.cells]
                number = _number_label(cells[0])
                label = _option_label(cells[0])
                if number is not None:
                    if current and current["text"] and len(current["options"]) >= 2:
                        questions.append({
                            "type": "SC",
                            "text": current["text"],
                            "options": current["options"],
                            "correct": [current["options"][0]],
                            "points": 1,
                        })
                    current = {"text": cells[1], "options": []}
                elif label and current is not None:
                    current["options"].append(cells[1])
            if current and current["text"] and len(current["options"]) >= 2:
                questions.append({
                    "type": "SC",
                    "text": current["text"],
                    "options": current["options"],
                    "correct": [current["options"][0]],
                    "points": 1,
                })

        elif column_count == 3:
            current = None
            for row in table.rows:
                cells = [_clean(cell.text) for cell in row.cells]
                number = _number_label(cells[0])
                label = _option_label(cells[0])
                if number is not None:
                    if current and current["text"] and len(current["options"]) >= 2:
                        correct = [option for option, mark in current["marked"] if mark == "+"]
                        questions.append({
                            "type": "MC",
                            "text": current["text"],
                            "options": current["options"],
                            "correct": correct,
                            "points": 3,
                        })
                    current = {"text": cells[1], "options": [], "marked": []}
                elif label and current is not None:
                    mark = "+" if cells[2].strip() == "+" else "-"
                    current["options"].append(cells[1])
                    current["marked"].append((cells[1], mark))
            if current and current["text"] and len(current["options"]) >= 2:
                correct = [option for option, mark in current["marked"] if mark == "+"]
                if correct:
                    questions.append({
                        "type": "MC",
                        "text": current["text"],
                        "options": current["options"],
                        "correct": correct,
                        "points": 3,
                    })

        elif column_count == 4:
            for index, row in enumerate(table.rows):
                cells = [_clean(cell.text) for cell in row.cells]
                number = _number_label(cells[0])
                if number is None:
                    continue

                left_items = []
                right_items = []
                for following in table.rows[index + 1:index + 6]:
                    following_cells = [_clean(cell.text) for cell in following.cells]
                    left_label = _option_label(following_cells[0])
                    if left_label and following_cells[1]:
                        left_items.append(following_cells[1])
                    right_number = _number_label(following_cells[2])
                    if right_number and following_cells[3]:
                        right_items.append(following_cells[3])

                left_items = left_items[:4]
                right_items = right_items[:4]
                if cells[1] and len(left_items) == 4 and len(right_items) == 4:
                    questions.append({
                        "type": "MT",
                        "text": cells[1],
                        "options": left_items + right_items,
                        "correct": ["A", "B", "C", "D"],
                        "points": 6,
                    })

    return questions


def _parse_paragraph_layout(document):
    paragraphs = [_clean(p.text) for p in document.paragraphs]
    questions = []
    question_text = None
    options = []
    pending_option = False
    expecting_question = False

    def save_question():
        nonlocal question_text, options
        if question_text and len(options) >= 2:
            questions.append({
                "type": "SC",
                "text": question_text,
                "options": options[:],
                "correct": [options[0]],
                "points": 1,
            })
        question_text = None
        options = []

    for line in paragraphs:
        if not line:
            continue
        if "тести мувофиқоварӣ" in line.casefold():
            break
        if _number_label(line):
            save_question()
            expecting_question = True
            pending_option = False
        elif re.fullmatch(r"[A-Da-d]\s*[).]", line):
            pending_option = True
        elif pending_option:
            options.append(line)
            pending_option = False
        elif expecting_question and not question_text:
            question_text = line
            expecting_question = False

    save_question()
    return questions


def parse_test_docx(stream):
    """Return validated SC, MC, and MT questions from the Word tables."""
    document = Document(stream)
    questions = _parse_table_layout(document)
    if not questions:
        questions = _parse_paragraph_layout(document)
    if not questions:
        raise ValueError("Дар ҳуҷҷат саволҳои маъқул ёфт нашуданд.")
    if any(len(q["options"]) < 2 for q in questions):
        raise ValueError("Баъзе саволҳо камтар аз ду ҷавоб доранд.")
    return questions
