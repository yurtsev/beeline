from dataclasses import dataclass
from datetime import datetime
from io import BytesIO

from openpyxl import Workbook


@dataclass(frozen=True)
class ExampleSpec:
    slug: str
    title: str
    description: str
    request_count: int
    engineer_count: int
    has_emergency: bool = False
    revision: int = 2


class ExampleBooks:
    """Синтетические заявки и инженеры, без персональных данных."""

    @staticmethod
    def scenarios() -> tuple[ExampleSpec, ...]:
        return (
            ExampleSpec(
                "regular",
                "Обычный рабочий день",
                "40 заявок, 12 инженеров, 6 районов и 4 типа транспорта. "
                "Подключения, дозаказы, разные навыки и смены.",
                40,
                12,
            ),
            ExampleSpec(
                "overload",
                "Дефицит инженеров",
                "60 заявок и 8 инженеров: узкие окна, дефицит специалистов. "
                "Изучите причины неназначения и попробуйте ручную правку.",
                60,
                8,
            ),
            ExampleSpec(
                "emergency",
                "Авария и перепланирование",
                "45 заявок, 12 инженеров и несколько аварий. "
                "Попробуйте выбытие инженера, отмену заявки и перепланирование.",
                45,
                12,
                True,
            ),
        )

    @staticmethod
    def build(spec: ExampleSpec, planning_at: datetime) -> dict[str, bytes]:
        locations = (
            ("Соколиная Гора", "Москва, Измайловский Вал, 2"),
            ("Соколиная Гора", "Москва, Большая Семёновская, 40"),
            ("Преображенское", "Москва, Преображенская площадь, 8"),
            ("Измайлово", "Москва, Первомайская, 42"),
            ("Соколиная Гора", "Москва, Щербаковская, 3"),
            ("Преображенское", "Москва, Электрозаводская, 21"),
            ("Соколиная Гора", "Москва, Мироновская, 18"),
            ("Сокольники", "Москва, Стромынка, 19"),
            ("Гольяново", "Москва, Хабаровская, 12"),
            ("Новогиреево", "Москва, Свободный проспект, 20"),
        )
        books: dict[str, bytes] = {}
        for role in ("requests", "engineers"):
            book = Workbook()
            sheet = book.active
            sheet["A1"] = "Восток"
            if role == "requests":
                sheet.append(
                    [
                        "Заявка",
                        "Тип заявки BK",
                        "Тип заявки HD",
                        "Начало",
                        "Окончание",
                        "Район",
                        "Адрес",
                        "Гигабитное подключение",
                        "Подключение",
                    ]
                )
                sheet.append(["Адрес офиса", locations[0][1]])
                for index in range(spec.request_count):
                    emergency = spec.has_emergency and index % 15 == 0
                    kind, detail = (
                        ("Глобальная проблема", "Авария")
                        if emergency
                        else (
                            ("Локальная заявка", "Нет линка"),
                            ("Локальная заявка", "Низкая скорость"),
                            ("Подключение", "Заявка на подключение"),
                            ("Дозаказ", "Дозаказ оборудования"),
                            ("Локальная заявка", "Работа с кабелем"),
                            ("Подключение", "Переключение на Гбит/с"),
                            ("Дозаказ", "Роутер. Замена техническим специалистом"),
                            ("Локальная заявка", "Разрывы"),
                        )[index % 8]
                    )
                    hour = 10 + index % 4
                    start = planning_at.replace(hour=hour, minute=0)
                    finish = start.replace(
                        hour=hour + 2 if spec.slug == "overload" or emergency else 18 + index % 2
                    )
                    district, address = locations[(index + 1) % len(locations)]
                    sheet.append(
                        [
                            index + 1,
                            kind,
                            detail,
                            start.strftime("%d.%m.%Y %H:%M"),
                            finish.strftime("%d.%m.%Y %H:%M"),
                            district,
                            address,
                            "Да" if kind == "Подключение" and index % 2 else "Нет",
                            ("fmc" if index % 2 else "fttb") if kind == "Подключение" else None,
                        ]
                    )
            else:
                sheet.append(
                    [
                        "Инженер",
                        "Стартовая точка",
                        "Начало смены",
                        "Конец смены",
                        "Навык 1",
                        "Навык 2",
                        "Навык 3",
                        "Тип транспорта",
                    ]
                )
                for index in range(spec.engineer_count):
                    district, address = locations[index % len(locations)]
                    skills = (
                        ("Локальные работы", "Аварийные работы", None),
                        ("Локальные работы", None, None),
                        ("Работы на подключение и дозаказы", None, None),
                        ("Локальные работы", "Работы на подключение и дозаказы", None),
                        (
                            "Локальные работы",
                            "Работы на подключение и дозаказы",
                            "Аварийные работы",
                        ),
                        ("Работы на подключение и дозаказы", "Аварийные работы", None),
                    )[index % 6]
                    sheet.append(
                        [
                            f"Демо-инженер {index + 1:02d} · {district}",
                            address,
                            ("09:00", "10:00", "09:00", "11:00")[index % 4],
                            ("18:00", "19:00", "17:00", "20:00")[index % 4],
                            *skills,
                            (
                                "Автомобиль",
                                "Пешеход",
                                "Велосипед",
                                "Общественный транспорт",
                            )[index % 4],
                        ]
                    )
            output = BytesIO()
            book.save(output)
            book.close()
            books[f"{spec.slug}-{role}.xlsx"] = output.getvalue()
        return books
