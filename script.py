from dataclasses import dataclass, field
from typing import Literal, Callable, Optional, List, Dict
import math
import random
import json
from datetime import datetime

# =============================================================================
# КОНСТАНТЫ И КОНФИГУРАЦИЯ
# =============================================================================

MM2_IN_M2 = 1_000_000.0
MM_IN_M = 1000.0
MIN_WALL_LENGTH = 600  # Минимальная допустимая длина стены

EdgeSide = Literal["left", "right", "top", "bottom"]

@dataclass
class KitchenConfig:
    """Централизованная конфигурация кухни."""

    # Зазоры и отступы
    gap_total_mm: int = 100  # Общий зазор (слева + справа)

    # Приоритет размеров модулей (в порядке предпочтения)
    module_priority: List[int] = field(default_factory=lambda: [600, 500, 800, 450, 400, 300])

    # Вероятность выбора приоритетного модуля в случайном алгоритме
    priority_probability: float = 0.7

    # Максимум попыток для случайного алгоритма
    max_layout_attempts: int = 100

    # Стоимости
    vypil_cost: float = 400.0  # За один выпил
    edge_price_per_m: float = 60.0  # За метр кромки

# Глобальный экземпляр конфигурации
CONFIG = KitchenConfig()

# Форматы листов по брендам
SHEET_FORMATS = {
    "dyatkovo": {"width_mm": 3500, "height_mm": 1750, "area_m2": 6.125},
    "egger": {"width_mm": 2800, "height_mm": 2070, "area_m2": 5.796},
    "kronospan": {"width_mm": 2800, "height_mm": 2070, "area_m2": 5.796},
    "lamarti": {"width_mm": 2750, "height_mm": 1830, "area_m2": 5.0325},
}

# Прайсы за 1 м²
CORPUS_PRICE_PER_M2 = {
    "dyatkovo": 1400.00,
    "egger": 1800.00,
    "lamarti": 1500.00,
    "kronospan": 1500.00,
}

FACADE_PRICE_PER_M2 = {
    # ЛДСП фасады
    "ldsp_dyatkovo": 1400.00,
    "ldsp_egger": 1800.00,
    "ldsp_lamarti": 1500.00,
    "ldsp_kronospan": 1500.00,
    # МДФ фасады (4 категории)
    "mdf_cat1": 5000.00,
    "mdf_cat2": 5500.00,
    "mdf_cat3": 6200.00,
    "mdf_cat4": 6500.00,
    # Пластик (5 категорий)
    "plastic_cat1": 7900.00,
    "plastic_cat2": 8500.00,
    "plastic_cat3": 10200.00,
    "plastic_cat4": 13100.00,
    "plastic_cat5": 15200.00,
}

# =============================================================================
# МОДЕЛИ ДАННЫХ
# =============================================================================

@dataclass
class Part:
    """Деталь мебели."""
    name: str
    width_mm: int
    height_mm: int
    qty: int
    edge_sides: List[EdgeSide]

    def area_m2(self) -> float:
        return self.width_mm * self.height_mm * self.qty / MM2_IN_M2

    def edge_length_m(self) -> float:
        per_piece_mm = 0
        for side in self.edge_sides:
            if side in ("left", "right"):
                per_piece_mm += self.height_mm
            else:
                per_piece_mm += self.width_mm
        return per_piece_mm * self.qty / MM_IN_M


def total_area_m2(parts: List[Part]) -> float:
    return sum(p.area_m2() for p in parts)


def total_edge_m(parts: List[Part]) -> float:
    return sum(p.edge_length_m() for p in parts)


@dataclass
class ModuleTemplate:
    """Шаблон модуля."""
    code: str
    name: str
    width_mm: int
    corpus_parts_fn: Callable[[], List[Part]]
    facade_parts_fn: Callable[[], List[Part]]
    row: str  # "base", "wall", "special"
    vypil_cost: float = 0.0

    def corpus_area_m2(self) -> float:
        return total_area_m2(self.corpus_parts_fn())

    def facades_area_m2(self) -> float:
        return total_area_m2(self.facade_parts_fn())

    def edge_total_m(self) -> float:
        return total_edge_m(self.corpus_parts_fn() + self.facade_parts_fn())


@dataclass
class KitchenLayout:
    """Раскладка кухни с метаинформацией."""
    wall_length: int
    available_length: int  # После вычета духовки
    base_modules: List[ModuleTemplate] = field(default_factory=list)
    wall_modules: List[ModuleTemplate] = field(default_factory=list)
    special_modules: List[ModuleTemplate] = field(default_factory=list)

    def all_modules(self) -> List[ModuleTemplate]:
        """Все модули в раскладке."""
        return self.base_modules + self.wall_modules + self.special_modules

    def total_width(self) -> int:
        """Общая ширина всех модулей."""
        return sum(m.width_mm for m in self.all_modules())

    def is_valid(self) -> bool:
        """Проверка, что раскладка валидна."""
        # Нижние и верхние модули не должны превышать доступную длину
        base_width = sum(m.width_mm for m in self.base_modules)
        wall_width = sum(m.width_mm for m in self.wall_modules)

        return (base_width <= self.available_length and 
                wall_width <= self.available_length)

# =============================================================================
# ФУНКЦИИ СОЗДАНИЯ ДЕТАЛЕЙ
# =============================================================================

def corpus_parts_base(width: int) -> List[Part]:
    """Базовый корпус нижней тумбы."""
    depth = 500
    height = 734
    parts: List[Part] = []

    parts.append(Part(
        name=f"Дно {width}",
        width_mm=width,
        height_mm=depth,
        qty=1,
        edge_sides=["left", "right", "top", "bottom"],
    ))

    for side in ("левая", "правая"):
        parts.append(Part(
            name=f"Боковина {side}",
            width_mm=depth,
            height_mm=height,
            qty=1,
            edge_sides=["left", "top"],
        ))

    rib_width = width - 32
    parts.append(Part(
        name="Ребро жесткости",
        width_mm=rib_width,
        height_mm=100,
        qty=2,
        edge_sides=["top", "bottom"],
    ))

    parts.append(Part(
        name="Полка",
        width_mm=rib_width,
        height_mm=depth,
        qty=1,
        edge_sides=["top", "bottom"],
    ))

    return parts


def facades_one_door_base(width: int) -> List[Part]:
    """Один фасад для нижнего модуля."""
    return [
        Part(
            name=f"Фасад нижний {width}",
            width_mm=width - 3,
            height_mm=747,
            qty=1,
            edge_sides=["left", "right", "top", "bottom"],
        )
    ]


def corpus_parts_wall(width: int) -> List[Part]:
    """Корпус навесного модуля."""
    depth = 284
    height = 720
    parts: List[Part] = []

    for side_name in ("Боковина левая", "Боковина правая"):
        parts.append(Part(
            name=side_name,
            width_mm=depth,
            height_mm=height,
            qty=1,
            edge_sides=["left", "top", "bottom"],
        ))

    inner_width = width - 32

    parts.append(Part(
        name="Дно",
        width_mm=inner_width,
        height_mm=depth,
        qty=1,
        edge_sides=["top", "bottom"],
    ))

    parts.append(Part(
        name="Верх",
        width_mm=inner_width,
        height_mm=depth,
        qty=1,
        edge_sides=["top", "bottom"],
    ))

    parts.append(Part(
        name="Полка",
        width_mm=inner_width,
        height_mm=depth,
        qty=2,
        edge_sides=["top", "bottom"],
    ))

    return parts


def wall_facades_two_doors(width: int) -> List[Part]:
    """Два фасада для навесного модуля."""
    door_width = (width - 6) // 2
    return [
        Part(
            name=f"Фасад верхний 1/2",
            width_mm=door_width,
            height_mm=717,
            qty=2,
            edge_sides=["left", "right", "top", "bottom"],
        )
    ]


def wall_facade_one_door(width: int) -> List[Part]:
    """Один фасад на весь навесной модуль."""
    return [
        Part(
            name=f"Фасад верхний {width}",
            width_mm=width - 4,
            height_mm=717,
            qty=1,
            edge_sides=["left", "right", "top", "bottom"],
        )
    ]


# Специальные модули
def corpus_parts_oven_base() -> List[Part]:
    """Корпус тумбы под духовку."""
    parts: List[Part] = []

    parts.append(Part(
        name="Дно тумбы под духовку",
        width_mm=600,
        height_mm=500,
        qty=1,
        edge_sides=["left", "right", "top", "bottom"],
    ))

    for side_name in ("Боковина левая", "Боковина правая"):
        parts.append(Part(
            name=side_name,
            width_mm=500,
            height_mm=696,
            qty=1,
            edge_sides=["left", "top"],
        ))

    parts.append(Part(
        name="Ребро жесткости",
        width_mm=568,
        height_mm=100,
        qty=2,
        edge_sides=["top", "bottom"],
    ))

    parts.append(Part(
        name="Полка",
        width_mm=568,
        height_mm=500,
        qty=1,
        edge_sides=["top", "bottom"],
    ))

    return parts


def facades_oven_base() -> List[Part]:
    """Фасад ящика тумбы под духовку."""
    return [
        Part(
            name="Фасад ящика духовки",
            width_mm=597,
            height_mm=97,
            qty=1,
            edge_sides=["left", "right", "top", "bottom"],
        )
    ]


def corpus_parts_oven_cabinet() -> List[Part]:
    """Корпус высокого шкафа над духовкой."""
    parts: List[Part] = []

    for side_name in ("Боковина левая", "Боковина правая"):
        parts.append(Part(
            name=side_name,
            width_mm=550,
            height_mm=2054,
            qty=1,
            edge_sides=["left", "right", "top"],
        ))

    parts.append(Part(
        name="Дно шкафа",
        width_mm=600,
        height_mm=550,
        qty=1,
        edge_sides=["left", "right", "top", "bottom"],
    ))

    parts.append(Part(
        name="Полка",
        width_mm=568,
        height_mm=500,
        qty=6,
        edge_sides=["top", "bottom"],
    ))

    return parts


def facades_oven_cabinet() -> List[Part]:
    """Фасады высокого шкафа."""
    return [
        Part(
            name="Фасад шкафа (верхний)",
            width_mm=597,
            height_mm=632,
            qty=2,
            edge_sides=["left", "right", "top", "bottom"],
        )
    ]


def corpus_parts_hood_cabinet() -> List[Part]:
    """Корпус навесного шкафа под вытяжку."""
    parts: List[Part] = []

    for side_name in ("Боковина левая", "Боковина правая"):
        parts.append(Part(
            name=side_name,
            width_mm=284,
            height_mm=720,
            qty=1,
            edge_sides=["left", "top", "bottom"],
        ))

    parts.append(Part(
        name="Верх (с выпилом под вытяжку)",
        width_mm=568,
        height_mm=284,
        qty=1,
        edge_sides=["top", "bottom"],
    ))

    parts.append(Part(
        name="Дно",
        width_mm=568,
        height_mm=284,
        qty=1,
        edge_sides=["top", "bottom"],
    ))

    parts.append(Part(
        name="Полка (с выпилом под вытяжку)",
        width_mm=568,
        height_mm=284,
        qty=1,
        edge_sides=["top", "bottom"],
    ))

    return parts


def facades_hood_cabinet() -> List[Part]:
    """Фасады модуля под вытяжку (отсутствуют)."""
    return []

# =============================================================================
# КАТАЛОГ МОДУЛЕЙ
# =============================================================================

# ИСПРАВЛЕНИЕ: Добавлен модуль 500мм
BASE_MODULES: List[ModuleTemplate] = [
    ModuleTemplate(
        code="BASE_300",
        name="Тумба нижняя 300 с полкой",
        width_mm=300,
        corpus_parts_fn=lambda: corpus_parts_base(300),
        facade_parts_fn=lambda: facades_one_door_base(300),
        row="base",
    ),
    ModuleTemplate(
        code="BASE_400",
        name="Тумба нижняя 400 с полкой",
        width_mm=400,
        corpus_parts_fn=lambda: corpus_parts_base(400),
        facade_parts_fn=lambda: facades_one_door_base(400),
        row="base",
    ),
    ModuleTemplate(
        code="BASE_450",
        name="Тумба нижняя 450 с полкой",
        width_mm=450,
        corpus_parts_fn=lambda: corpus_parts_base(450),
        facade_parts_fn=lambda: facades_one_door_base(450),
        row="base",
    ),
    ModuleTemplate(
        code="BASE_500",  # ⭐ НОВЫЙ МОДУЛЬ
        name="Тумба нижняя 500 с полкой",
        width_mm=500,
        corpus_parts_fn=lambda: corpus_parts_base(500),
        facade_parts_fn=lambda: facades_one_door_base(500),
        row="base",
    ),
    ModuleTemplate(
        code="BASE_600",
        name="Тумба нижняя 600 с полкой",
        width_mm=600,
        corpus_parts_fn=lambda: corpus_parts_base(600),
        facade_parts_fn=lambda: facades_one_door_base(600),
        row="base",
    ),
    ModuleTemplate(
        code="BASE_800",
        name="Тумба нижняя 800 с полкой",
        width_mm=800,
        corpus_parts_fn=lambda: corpus_parts_base(800),
        facade_parts_fn=lambda: facades_one_door_base(800),
        row="base",
    ),
]

# ИСПРАВЛЕНИЕ: Добавлен модуль 500мм
WALL_MODULES: List[ModuleTemplate] = [
    ModuleTemplate(
        code="WALL_300_1D",
        name="Шкаф навесной 300, 1 дверь",
        width_mm=300,
        corpus_parts_fn=lambda: corpus_parts_wall(300),
        facade_parts_fn=lambda: wall_facade_one_door(300),
        row="wall",
    ),
    ModuleTemplate(
        code="WALL_400_1D",
        name="Шкаф навесной 400, 1 дверь",
        width_mm=400,
        corpus_parts_fn=lambda: corpus_parts_wall(400),
        facade_parts_fn=lambda: wall_facade_one_door(400),
        row="wall",
    ),
    ModuleTemplate(
        code="WALL_450_1D",
        name="Шкаф навесной 450, 1 дверь",
        width_mm=450,
        corpus_parts_fn=lambda: corpus_parts_wall(450),
        facade_parts_fn=lambda: wall_facade_one_door(450),
        row="wall",
    ),
    ModuleTemplate(
        code="WALL_500_1D",  # ⭐ НОВЫЙ МОДУЛЬ
        name="Шкаф навесной 500, 1 дверь",
        width_mm=500,
        corpus_parts_fn=lambda: corpus_parts_wall(500),
        facade_parts_fn=lambda: wall_facade_one_door(500),
        row="wall",
    ),
    ModuleTemplate(
        code="WALL_600_2D",
        name="Шкаф навесной 600, 2 двери",
        width_mm=600,
        corpus_parts_fn=lambda: corpus_parts_wall(600),
        facade_parts_fn=lambda: wall_facades_two_doors(600),
        row="wall",
    ),
    ModuleTemplate(
        code="WALL_800_2D",
        name="Шкаф навесной 800, 2 двери",
        width_mm=800,
        corpus_parts_fn=lambda: corpus_parts_wall(800),
        facade_parts_fn=lambda: wall_facades_two_doors(800),
        row="wall",
    ),
]

SPECIAL_MODULES: List[ModuleTemplate] = [
    ModuleTemplate(
        code="OVEN_BASE_600",
        name="Тумба под духовку 600",
        width_mm=600,
        corpus_parts_fn=corpus_parts_oven_base,
        facade_parts_fn=facades_oven_base,
        row="special",
        vypil_cost=0.0,
    ),
    ModuleTemplate(
        code="OVEN_CABINET_600",
        name="Шкаф над духовкой 600 (высокий 2054 мм)",
        width_mm=600,
        corpus_parts_fn=corpus_parts_oven_cabinet,
        facade_parts_fn=facades_oven_cabinet,
        row="special",
        vypil_cost=0.0,
    ),
    ModuleTemplate(
        code="HOOD_CABINET_600",
        name="Шкаф под вытяжку 600 (навесной, без фасада)",
        width_mm=600,
        corpus_parts_fn=corpus_parts_hood_cabinet,
        facade_parts_fn=facades_hood_cabinet,
        row="special",
        vypil_cost=2 * CONFIG.vypil_cost,
    ),
]

# Модули духовок (подмножество SPECIAL_MODULES для удобства выбора)
OVEN_MODULES: List[ModuleTemplate] = [
    m for m in SPECIAL_MODULES if m.code.startswith("OVEN_")
]


# =============================================================================
# АЛГОРИТМЫ РАСКЛАДКИ
# =============================================================================

def get_module_priority(module: ModuleTemplate) -> int:
    """Возвращает приоритет модуля (меньше = выше)."""
    try:
        return CONFIG.module_priority.index(module.width_mm)
    except ValueError:
        return len(CONFIG.module_priority)


def _greedy_layout(target_width: int, modules: List[ModuleTemplate]) -> List[ModuleTemplate]:
    """Жадный алгоритм с приоритетом."""
    candidates = sorted(modules, key=get_module_priority)
    result: List[ModuleTemplate] = []
    remaining = target_width

    while remaining > 0:
        placed = None
        for module in candidates:
            if module.width_mm <= remaining:
                placed = module
                break
        if placed is None:
            break
        result.append(placed)
        remaining -= placed.width_mm

    return result


def _find_varied_layout(
    target_width: int,
    modules: List[ModuleTemplate],
    max_attempts: int = None,
) -> Optional[List[ModuleTemplate]]:
    """Поиск разнообразной раскладки с приоритетом."""
    if max_attempts is None:
        max_attempts = CONFIG.max_layout_attempts

    best_solution = None
    best_variety_score = -1
    min_remainder = float("inf")

    for _ in range(max_attempts):
        layout: List[ModuleTemplate] = []
        remaining = target_width
        used_widths = set()

        shuffled = modules.copy()
        random.shuffle(shuffled)
        shuffled = sorted(shuffled, key=lambda m: (get_module_priority(m), random.random()))

        while remaining > 0:
            suitable = [m for m in shuffled if m.width_mm <= remaining]
            if not suitable:
                break

            # С вероятностью CONFIG.priority_probability выбираем приоритетный
            if random.random() < CONFIG.priority_probability and len(suitable) > 0:
                chosen = suitable[0]
            else:
                chosen = random.choice(suitable)

            layout.append(chosen)
            used_widths.add(chosen.width_mm)
            remaining -= chosen.width_mm

        variety_score = len(used_widths)
        remainder = remaining

        is_better = (
            variety_score > best_variety_score
            or (variety_score == best_variety_score and remainder < min_remainder)
        )

        if is_better and remainder >= 0:
            best_solution = layout
            best_variety_score = variety_score
            min_remainder = remainder
            if remainder == 0 and variety_score >= 3:
                break

    return best_solution


def auto_layout_row(
    length_mm: int,
    modules: List[ModuleTemplate],
    prefer_variety: bool = True,
) -> List[ModuleTemplate]:
    """Автоматический подбор модулей для ряда."""
    # ИСПРАВЛЕНИЕ: зазор вычитается один раз, как единое значение
    usable = length_mm - CONFIG.gap_total_mm

    if usable <= 0:
        return []

    available = modules.copy()

    if prefer_variety:
        best_layout = _find_varied_layout(usable, available)
        if best_layout:
            return best_layout

    return _greedy_layout(usable, available)


def build_wall_from_base(
    base_layout: List[ModuleTemplate],
    add_hood: bool = True
) -> List[ModuleTemplate]:
    """Строит верхний ряд по аналогии с нижним."""
    wall_layout: List[ModuleTemplate] = []
    hood_added = False

    for base_mod in base_layout:
        width = base_mod.width_mm
        candidates = [m for m in WALL_MODULES if m.width_mm == width]

        if not candidates:
            continue

        # ИСПРАВЛЕНИЕ: проверка наличия модулей 600мм для вытяжки
        if add_hood and not hood_added and width == 600:
            # Ищем модуль под вытяжку
            hood_module = next(
                (m for m in SPECIAL_MODULES if m.code == "HOOD_CABINET_600"),
                None
            )
            if hood_module:
                wall_layout.append(hood_module)
                hood_added = True
                continue

        # Обычный верхний модуль
        chosen = candidates[0]
        wall_layout.append(chosen)

    return wall_layout

# =============================================================================
# РАСЧЁТ СТОИМОСТИ
# =============================================================================

@dataclass
class ModulePriceBreakdown:
    template_code: str
    template_name: str
    row: str
    brand_corpus: str
    brand_facade: str
    corpus_area_m2: float
    facades_area_m2: float
    edge_m: float
    corpus_cost: float
    facades_cost: float
    edge_cost: float
    vypil_cost: float
    total_cost: float


def price_for_module(
    template: ModuleTemplate,
    brand_corpus: str,
    brand_facade: str,
) -> ModulePriceBreakdown:
    S_corpus = template.corpus_area_m2()
    S_facade = template.facades_area_m2()
    L_edge = template.edge_total_m()

    corpus_cost = S_corpus * CORPUS_PRICE_PER_M2[brand_corpus]
    facades_cost = S_facade * FACADE_PRICE_PER_M2[brand_facade]
    edge_cost = L_edge * CONFIG.edge_price_per_m
    vypil_cost = template.vypil_cost

    total = corpus_cost + facades_cost + edge_cost + vypil_cost

    return ModulePriceBreakdown(
        template_code=template.code,
        template_name=template.name,
        row=template.row,
        brand_corpus=brand_corpus,
        brand_facade=brand_facade,
        corpus_area_m2=S_corpus,
        facades_area_m2=S_facade,
        edge_m=L_edge,
        corpus_cost=corpus_cost,
        facades_cost=facades_cost,
        edge_cost=edge_cost,
        vypil_cost=vypil_cost,
        total_cost=total,
    )


@dataclass
class KitchenPriceBreakdown:
    modules: List[ModulePriceBreakdown]
    total_corpus_area_m2: float
    total_facades_area_m2: float
    total_edge_m: float
    total_corpus_cost: float
    total_facades_cost: float
    total_edge_cost: float
    total_vypil_cost: float
    total_cost: float
    corpus_sheets: Dict[str, int]


def calculate_sheets(area_m2: float, brand: str) -> int:
    sheet_area = SHEET_FORMATS[brand]["area_m2"]
    return math.ceil(area_m2 / sheet_area)


def price_for_kitchen(
    templates: List[ModuleTemplate],
    brand_corpus: str,
    brand_facade: str,
) -> KitchenPriceBreakdown:
    modules_prices: List[ModulePriceBreakdown] = []
    for t in templates:
        modules_prices.append(price_for_module(t, brand_corpus, brand_facade))

    total_corpus_area = sum(m.corpus_area_m2 for m in modules_prices)
    total_facades_area = sum(m.facades_area_m2 for m in modules_prices)
    total_edge = sum(m.edge_m for m in modules_prices)

    total_corpus_cost = sum(m.corpus_cost for m in modules_prices)
    total_facades_cost = sum(m.facades_cost for m in modules_prices)
    total_edge_cost = sum(m.edge_cost for m in modules_prices)
    total_vypil_cost = sum(m.vypil_cost for m in modules_prices)

    total = total_corpus_cost + total_facades_cost + total_edge_cost + total_vypil_cost

    corpus_sheets = {
        brand: calculate_sheets(total_corpus_area, brand)
        for brand in CORPUS_PRICE_PER_M2.keys()
    }

    return KitchenPriceBreakdown(
        modules=modules_prices,
        total_corpus_area_m2=total_corpus_area,
        total_facades_area_m2=total_facades_area,
        total_edge_m=total_edge,
        total_corpus_cost=total_corpus_cost,
        total_facades_cost=total_facades_cost,
        total_edge_cost=total_edge_cost,
        total_vypil_cost=total_vypil_cost,
        total_cost=total,
        corpus_sheets=corpus_sheets,
    )


def get_facade_display_name(brand: str) -> str:
    """Возвращает человекочитаемое название фасада."""
    if brand.startswith("ldsp_"):
        return f"ЛДСП {brand.replace('ldsp_', '').capitalize()}"
    elif brand.startswith("mdf_cat"):
        cat_num = brand.replace("mdf_cat", "")
        return f"МДФ {cat_num} категория"
    elif brand.startswith("plastic_cat"):
        cat_num = brand.replace("plastic_cat", "")
        return f"Пластик {cat_num} категория"
    return brand

# =============================================================================
# ОТЧЁТ
# =============================================================================

def print_report(kitchen: KitchenPriceBreakdown, brand_corpus: str, brand_facade: str):
    """Вывод отчёта."""

    print("=" * 70)
    print("ОТЧЁТ ПО РАСЧЁТУ СТОИМОСТИ КУХНИ")
    print("=" * 70)
    print()

    print("1. ГЕОМЕТРИЧЕСКИЕ ПАРАМЕТРЫ")
    print("-" * 70)
    print(f"1.1 Общая площадь изделия: {kitchen.total_corpus_area_m2:.2f} м²")
    print(f"1.2 Общее количество кромки: {kitchen.total_edge_m:.2f} м")
    print(f"1.3 Общая площадь фасадов: {kitchen.total_facades_area_m2:.2f} м²")
    print(f"1.4 Примерное количество листов корпуса ({brand_corpus}): "
          f"{kitchen.corpus_sheets[brand_corpus]} шт")
    print()

    print("2. СТОИМОСТЬ ПО БРЕНДАМ")
    print("-" * 70)

    print("2.1 СТОИМОСТЬ КОРПУСА ЛДСП:")
    for idx, (brand, sheets) in enumerate(kitchen.corpus_sheets.items(), 1):
        area = kitchen.total_corpus_area_m2
        cost = area * CORPUS_PRICE_PER_M2[brand]
        brand_name = brand.capitalize()
        print(f"2.1.{idx}. Стоимость корпуса ЛДСП {brand_name} примерно "
              f"{cost:.0f} р - {area:.2f} м². Примерное количество листов {sheets}")
    print()

    print(f"2.2 Стоимость кромления: {kitchen.total_edge_cost:.0f} р "
          f"примерно {kitchen.total_edge_m:.1f} м")
    print()

    # Варианты стоимости фасадов
    print("2.3 ВАРИАНТЫ ФАСАДОВ:")
    print()

    # ЛДСП фасады
    print("2.3.1 ЛДСП:")
    ldsp_brands = ["ldsp_dyatkovo", "ldsp_egger", "ldsp_lamarti", "ldsp_kronospan"]
    for brand in ldsp_brands:
        facade_area = kitchen.total_facades_area_m2
        facade_cost = facade_area * FACADE_PRICE_PER_M2[brand]
        brand_name = brand.replace("ldsp_", "").capitalize()
        print(f"  - {brand_name}: {facade_cost:.0f} р ({facade_area:.2f} м²)")
    print()

    # МДФ фасады
    print("2.3.2 МДФ:")
    for cat in range(1, 5):
        brand = f"mdf_cat{cat}"
        facade_area = kitchen.total_facades_area_m2
        facade_cost = facade_area * FACADE_PRICE_PER_M2[brand]
        print(f"  - Категория {cat}: {facade_cost:.0f} р ({facade_area:.2f} м²)")
    print()

    # Пластик
    print("2.3.3 Пластик:")
    for cat in range(1, 6):
        brand = f"plastic_cat{cat}"
        facade_area = kitchen.total_facades_area_m2
        facade_cost = facade_area * FACADE_PRICE_PER_M2[brand]
        print(f"  - Категория {cat}: {facade_cost:.0f} р ({facade_area:.2f} м²)")
    print()

    if kitchen.total_vypil_cost > 0:
        print(f"2.4 Стоимость выпилов: {kitchen.total_vypil_cost:.0f} р")
        print()

    print("3. ИТОГОВАЯ СТОИМОСТЬ ПО ВЫБРАННОЙ КОМБИНАЦИИ")
    print("-" * 70)
    print(f"Корпус: {brand_corpus.capitalize()}")
    print(f"Фасады: {get_facade_display_name(brand_facade)}")
    print()
    print(f"Стоимость корпуса: {kitchen.total_corpus_cost:.0f} р")
    print(f"Стоимость фасадов: {kitchen.total_facades_cost:.0f} р")
    print(f"Стоимость кромления: {kitchen.total_edge_cost:.0f} р")
    if kitchen.total_vypil_cost > 0:
        print(f"Стоимость выпилов: {kitchen.total_vypil_cost:.0f} р")
    print(f"\n>>> ИТОГО ПО КУХНЕ: {kitchen.total_cost:.0f} р <<<")
    print()

    print("4. ДЕТАЛИЗАЦИЯ ПО МОДУЛЯМ")
    print("-" * 70)

    # Группируем по типам
    base_modules = [m for m in kitchen.modules if m.row == "base"]
    wall_modules = [m for m in kitchen.modules if m.row == "wall"]
    special_modules = [m for m in kitchen.modules if m.row == "special"]

    if base_modules:
        print("Нижний ряд:")
        for idx, m in enumerate(base_modules, 1):
            print(f"  {idx}. {m.template_name} ({m.template_code}) - {m.total_cost:.0f} р")

    if wall_modules:
        print("\nВерхний ряд:")
        for idx, m in enumerate(wall_modules, 1):
            print(f"  {idx}. {m.template_name} ({m.template_code}) - {m.total_cost:.0f} р")

    if special_modules:
        print("\nСпециальные модули:")
        for idx, m in enumerate(special_modules, 1):
            vypil_str = f" (вкл. выпилы {m.vypil_cost:.0f} р)" if m.vypil_cost > 0 else ""
            print(f"  {idx}. {m.template_name} ({m.template_code}) - {m.total_cost:.0f} р{vypil_str}")

    print()
    print("=" * 70)

# =============================================================================
# ПОЛЬЗОВАТЕЛЬСКИЙ ИНТЕРФЕЙС
# =============================================================================

def validate_wall_length(length: int) -> tuple[bool, str]:
    """Валидация длины стены."""
    if length < MIN_WALL_LENGTH:
        return False, f"Длина стены должна быть не менее {MIN_WALL_LENGTH} мм"
    if length > 10000:
        return False, "Длина стены не должна превышать 10000 мм"
    return True, ""


def choose_kitchen_type():
    """Выбор типа кухни."""
    print("\nВыберите тип кухни:")
    print("1. Прямая")
    print("2. П-образная (в разработке)")
    print("3. Угловая (в разработке)")

    while True:
        choice = input("Введите номер (1-3): ").strip()
        if choice == "1":
            return "straight"
        elif choice in ("2", "3"):
            print("Этот тип кухни ещё не поддерживается. Выберите прямую кухню.")
        else:
            print("Неверный выбор, попробуйте ещё раз.")


def choose_rows_mode():
    """Выбор рядов."""
    print("\nЧто считать:")
    print("1. Только нижний ряд")
    print("2. Только верхний ряд")
    print("3. Оба ряда")

    while True:
        choice = input("Введите номер (1-3): ").strip()
        if choice == "1":
            return "base"
        elif choice == "2":
            return "wall"
        elif choice == "3":
            return "both"
        print("Неверный выбор, попробуйте ещё раз.")


def choose_oven_module() -> Optional[ModuleTemplate]:
    """Выбор модуля под духовку."""
    print("\nДобавить модуль под духовку?")
    print("0. Нет")
    print("1. Тумба под духовку 600")
    print("2. Шкаф над духовкой 600 (высокий 2054 мм)")

    while True:
        choice = input("Введите номер (0-2): ").strip()
        if choice == "0":
            return None
        elif choice == "1":
            return next((m for m in SPECIAL_MODULES if m.code == "OVEN_BASE_600"), None)
        elif choice == "2":
            return next((m for m in SPECIAL_MODULES if m.code == "OVEN_CABINET_600"), None)
        print("Неверный выбор, попробуйте ещё раз.")


def ask_wall_length():
    """Запрос длины стены."""
    while True:
        try:
            length = int(input("\nВведите длину стены в мм: ").strip())
            valid, message = validate_wall_length(length)
            if valid:
                return length
            print(f"Ошибка: {message}")
        except ValueError:
            print("Введите целое число.")


def choose_brand_corpus():
    """Выбор бренда корпуса."""
    brands = list(CORPUS_PRICE_PER_M2.keys())
    print("\nВыберите бренд для корпуса:")
    for idx, brand in enumerate(brands, 1):
        print(f"{idx}. {brand.capitalize()}")

    while True:
        try:
            choice = int(input("Введите номер (1-4): ").strip())
            if 1 <= choice <= len(brands):
                return brands[choice - 1]
            print("Неверный номер.")
        except ValueError:
            print("Введите число.")


def choose_brand_facade():
    """Выбор типа и бренда фасадов."""
    print("\nВыберите тип фасадов:")
    print("1. ЛДСП")
    print("2. МДФ")
    print("3. Пластик")

    while True:
        facade_type = input("Введите номер (1-3): ").strip()

        if facade_type == "1":
            print("\nВыберите бренд ЛДСП для фасадов:")
            ldsp_brands = ["ldsp_dyatkovo", "ldsp_egger", "ldsp_lamarti", "ldsp_kronospan"]
            for idx, brand in enumerate(ldsp_brands, 1):
                brand_name = brand.replace("ldsp_", "").capitalize()
                price = FACADE_PRICE_PER_M2[brand]
                print(f"{idx}. {brand_name} ({price:.0f} р/м²)")

            while True:
                try:
                    choice = int(input("Введите номер (1-4): ").strip())
                    if 1 <= choice <= len(ldsp_brands):
                        return ldsp_brands[choice - 1]
                    print("Неверный номер.")
                except ValueError:
                    print("Введите число.")

        elif facade_type == "2":
            print("\nВыберите категорию МДФ:")
            for cat in range(1, 5):
                brand = f"mdf_cat{cat}"
                price = FACADE_PRICE_PER_M2[brand]
                print(f"{cat}. МДФ {cat} категория ({price:.0f} р/м²)")

            while True:
                try:
                    choice = int(input("Введите номер (1-4): ").strip())
                    if 1 <= choice <= 4:
                        return f"mdf_cat{choice}"
                    print("Неверный номер.")
                except ValueError:
                    print("Введите число.")

        elif facade_type == "3":
            print("\nВыберите категорию Пластика:")
            for cat in range(1, 6):
                brand = f"plastic_cat{cat}"
                price = FACADE_PRICE_PER_M2[brand]
                print(f"{cat}. Пластик {cat} категория ({price:.0f} р/м²)")

            while True:
                try:
                    choice = int(input("Введите номер (1-5): ").strip())
                    if 1 <= choice <= 5:
                        return f"plastic_cat{choice}"
                    print("Неверный номер.")
                except ValueError:
                    print("Введите число.")

        else:
            print("Неверный выбор, попробуйте ещё раз.")

# =============================================================================
# ГЛАВНАЯ ФУНКЦИЯ
# =============================================================================

def main(wall_length: int = 3000, use_oven: bool = True, layout_mode: str = "both"):
    """
    Главная функция программы с исправленной логикой и улучшенным выводом.

    ИСПРАВЛЕНИЯ:
    - Правильный расчет available_length (вычитается духовка)
    - Духовка всегда добавляется в special_modules
    - Правильная инициализация KitchenLayout с wall_length и available_length
    - Добавлена переменная oven_type для различения типов духовок
    - Улучшенный вывод статистики по рядам
    - Добавлен расчет остатка/превышения длины
    """
    print("=" * 80)
    print("ПРОГРАММА РАСЧЁТА КУХНИ")
    print("=" * 80)
    print(f"Длина стены: {wall_length} мм")
    print(f"Использовать духовку: {'Да' if use_oven else 'Нет'}")
    print(f"Режим раскладки: {layout_mode}")
    print()

    # Выбираем духовку
    oven_module = None
    oven_type = None  # "base" или "cabinet"

    if use_oven:
        oven_module = random.choice(OVEN_MODULES)
        if oven_module:
            # Определяем тип духовки
            if oven_module.code == "OVEN_BASE_600":
                oven_type = "base"
            elif oven_module.code == "OVEN_CABINET_600":
                oven_type = "cabinet"
            print(f"✓ Модуль под духовку: {oven_module.name} ({oven_module.width_mm} мм, тип: {oven_type})")

    # ИСПРАВЛЕНИЕ: Правильно вычитаем ширину духовки из доступной длины
    available_length = wall_length
    if oven_module:
        available_length -= oven_module.width_mm
        print(f"✓ Доступная длина для модулей: {available_length} мм")
        print(f"  (стена {wall_length} мм - духовка {oven_module.width_mm} мм = {available_length} мм)")
    print()

    # ИСПРАВЛЕНИЕ: Правильная инициализация KitchenLayout
    layout = KitchenLayout(
        wall_length=wall_length,
        available_length=available_length
    )

    # Подбор нижнего ряда
    if layout_mode in ["base", "both"]:
        print(f"Подбор нижних модулей для длины {available_length} мм...")
        base_layout = auto_layout_row(available_length, BASE_MODULES, prefer_variety=True)

        if base_layout:
            layout.base_modules = base_layout
            base_width = sum(m.width_mm for m in base_layout)
            print(f"✓ Подобрано нижних модулей: {len(base_layout)}, ширина {base_width} мм")
        else:
            print("✗ Не удалось подобрать нижний ряд")

    # Подбор верхнего ряда (только для режима wall)
    if layout_mode == "wall":
        print(f"Подбор верхних модулей для длины {available_length} мм...")
        wall_layout = auto_layout_row(available_length, WALL_MODULES, prefer_variety=True)

        if wall_layout:
            layout.wall_modules = wall_layout
            wall_width = sum(m.width_mm for m in wall_layout)
            print(f"✓ Подобрано верхних модулей: {len(wall_layout)}, ширина {wall_width} мм")
        else:
            print("✗ Не удалось подобрать верхний ряд")

    # Формирование верхнего ряда по нижнему (для режима both)
    if layout_mode == "both":
        print("Формирование верхнего ряда по аналогии с нижним...")

        if layout.base_modules:
            wall_layout = []
            for base_module in layout.base_modules:
                matching_wall = find_matching_module(base_module, WALL_MODULES)
                if matching_wall:
                    wall_layout.append(matching_wall)

            layout.wall_modules = wall_layout
            if wall_layout:
                wall_width = sum(m.width_mm for m in wall_layout)
                print(f"✓ Сформировано верхних модулей: {len(wall_layout)}, ширина {wall_width} мм")

    # ИСПРАВЛЕНИЕ: Правильно добавляем духовку в special_modules
    if oven_module:
        layout.special_modules.append(oven_module)
        print(f"✓ Духовка добавлена в специальные модули")

    # Получаем все модули
    all_modules = layout.all_modules()
    total_width = layout.total_width()

    # Проверка на превышение
    if total_width > wall_length:
        print()
        print("⚠ ПРЕДУПРЕЖДЕНИЕ: Раскладка превышает доступную длину!")
        print(f"  Требуется: {total_width} мм")
        print(f"  Доступно: {wall_length} мм")
        print(f"  Превышение: {total_width - wall_length} мм")

    if not all_modules:
        print("Нет ни одного модуля для расчёта.")
        return

    # УЛУЧШЕННЫЙ ВЫВОД (из v13)
    print()
    print("=" * 80)
    print("ИТОГОВАЯ РАСКЛАДКА")
    print("=" * 80)
    print(f"Всего модулей в кухне: {len(all_modules)}")
    print()

    # Детальная статистика по рядам
    print("Распределение по рядам:")
    if layout.base_modules:
        base_width = sum(m.width_mm for m in layout.base_modules)
        print(f"  Нижний ряд: {len(layout.base_modules)} модулей, ширина {base_width} мм")

    if layout.wall_modules:
        wall_width = sum(m.width_mm for m in layout.wall_modules)
        print(f"  Верхний ряд: {len(layout.wall_modules)} модулей, ширина {wall_width} мм")

    if layout.special_modules:
        special_width = sum(m.width_mm for m in layout.special_modules)
        print(f"  Специальные: {len(layout.special_modules)} модулей, ширина {special_width} мм")

    print()
    print(f"Общая ширина модулей: {total_width} мм")
    print(f"Длина стены: {wall_length} мм")

    # Расчет остатка/превышения (улучшение из v13)
    difference = wall_length - total_width
    if difference > 0:
        print(f"Остаток: {difference} мм")
    elif difference < 0:
        print(f"Превышение: {abs(difference)} мм ⚠")
    else:
        print("Точное совпадение ✓")

    # Состав кухни
    print()
    print("Состав кухни:")
    for idx, m in enumerate(all_modules, 1):
        row_labels = {"base": "Нижний", "wall": "Верхний", "special": "Специальный"}
        row_label = row_labels.get(m.row, m.row)
        print(f"  {idx}. [{row_label}] {m.name} ({m.width_mm} мм)")

    # Выбор брендов
    brand_corpus = choose_brand_corpus()
    brand_facade = choose_brand_facade()

    # Расчёт стоимости
    print()
    print("Расчёт стоимости...")
    kitchen = price_for_kitchen(all_modules, brand_corpus, brand_facade)

    # Вывод отчёта
    print()
    print_report(kitchen, brand_corpus, brand_facade)


if __name__ == "__main__":
    main()