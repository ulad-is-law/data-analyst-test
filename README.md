# Тестовое задание: Специалист по анализу данных

Комплексный анализ внешней торговли Республики Беларусь на основе официальных данных Белстата, НБРБ, Open-Meteo и UN Comtrade.

## Структура репозитория

| Задание | Тема | Инструменты | Подробный отчёт |
| :--- | :--- | :--- | :--- |
| **Задание 1** | Анализ важнейших видов экспорта и импорта РБ (2000–2021 гг.): тренды, торговый баланс, кризисы и аномалии | Power BI (`.pbix`) | [task_1/README.md](task_1/README.md) |
| **Задание 2** | Декомпозиция, анализ влияния курса `BYN/USD` и погоды, прогнозирование торговли свежими арбузами (ТН ВЭД `080711`) на 2022–2024 гг. | Python, `PyMuPDF`, `statsmodels`, `scikit-learn`, `XGBoost` | [task_2/README.md](task_2/README.md) |
| **Задание 3** | Кластеризация торговых партнёров РБ по товарной структуре (2021 г.), профилирование сегментов, `PCA` и карта мира | Python, `UN Comtrade API`, `K-Means`, `PCA`, `matplotlib` | [task_3/README.md](task_3/README.md) |

## Быстрый старт (Python-задания)

```bash
pip install -r requirements.txt
jupyter notebook task_2/notebooks/analysis.ipynb
jupyter notebook task_3/notebooks/clustering.ipynb
```