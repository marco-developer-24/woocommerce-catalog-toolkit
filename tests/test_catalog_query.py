import unittest

from src.application.catalog_query import query_catalog
from src.operations.common import BLOCKED, EXCLUDED, READY, REVIEW


class CatalogQueryTests(unittest.TestCase):
    def setUp(self):
        self.items = [
            self.item(2, "Mouse inalámbrico", "M-02", "Accesorios", "1250,00", READY),
            self.item(3, "Teclado mecánico", "K-03", "Periféricos", "35000", REVIEW),
            self.item(4, "Mouse gamer", "M-04", "Accesorios", "8500", READY),
            self.item(5, "Cable USB", "C-05", "Accesorios", "", BLOCKED),
            self.item(6, "Monitor", "MON-06", "Pantallas", "invalid", EXCLUDED),
        ]

    @staticmethod
    def item(row_number, name, sku, category, price, status):
        return {
            "row_number": row_number,
            "row": {"Name": name, "SKU": sku, "Price": price},
            "category": category,
            "technical_status": status,
            "status": "NOT_SELECTED",
        }

    def query(self, **kwargs):
        return query_catalog(
            self.items,
            name_column="Name",
            sku_column="SKU",
            price_column="Price",
            **kwargs,
        )

    def test_search_matches_name_sku_and_category(self):
        self.assertEqual([item["row_number"] for item in self.query(search="mouse")], [2, 4])
        self.assertEqual([item["row_number"] for item in self.query(search="m-04")], [4])
        self.assertEqual([item["row_number"] for item in self.query(search="pantallas")], [6])

    def test_status_filter_uses_technical_status_not_selection(self):
        result = self.query(status=READY)
        self.assertEqual([item["row_number"] for item in result], [2, 4])

    def test_category_filter_is_normalized_and_exact(self):
        result = self.query(category="  ACCESORIOS ")
        self.assertEqual([item["row_number"] for item in result], [2, 4, 5])

    def test_price_sort_is_global_and_missing_values_stay_last_descending(self):
        ascending = self.query(sort_by="price", sort_direction="asc")
        descending = self.query(sort_by="price", sort_direction="desc")
        self.assertEqual([item["row_number"] for item in ascending], [2, 4, 3, 5, 6])
        self.assertEqual([item["row_number"] for item in descending], [3, 4, 2, 5, 6])

    def test_name_sku_and_category_sorting(self):
        self.assertEqual(
            [item["row_number"] for item in self.query(sort_by="name")],
            [5, 6, 4, 2, 3],
        )
        self.assertEqual(
            [item["row_number"] for item in self.query(sort_by="sku", sort_direction="desc")],
            [6, 4, 2, 3, 5],
        )
        self.assertEqual(
            [item["row_number"] for item in self.query(sort_by="category")],
            [2, 4, 5, 6, 3],
        )

    def test_search_status_category_and_sort_can_be_combined(self):
        result = self.query(
            search="mouse",
            status=READY,
            category="Accesorios",
            sort_by="price",
            sort_direction="desc",
        )
        self.assertEqual([item["row_number"] for item in result], [4, 2])

    def test_query_does_not_mutate_items(self):
        before = [
            (item["row_number"], dict(item["row"]), item["status"])
            for item in self.items
        ]
        self.query(search="mouse", sort_by="price", sort_direction="desc")
        after = [
            (item["row_number"], dict(item["row"]), item["status"])
            for item in self.items
        ]
        self.assertEqual(after, before)

    def test_rejects_invalid_query_options(self):
        with self.assertRaisesRegex(ValueError, "Unsupported catalog status"):
            self.query(status="SELECTED")
        with self.assertRaisesRegex(ValueError, "Unsupported sort field"):
            self.query(sort_by="stock")
        with self.assertRaisesRegex(ValueError, "Unsupported sort direction"):
            self.query(sort_direction="sideways")
        with self.assertRaisesRegex(ValueError, "Unsupported catalog status"):
            self.query(status=["ready"])
        with self.assertRaisesRegex(ValueError, "Unsupported sort field"):
            self.query(sort_by=["price"])
        with self.assertRaisesRegex(ValueError, "Unsupported sort direction"):
            self.query(sort_direction=["asc"])


if __name__ == "__main__":
    unittest.main()
