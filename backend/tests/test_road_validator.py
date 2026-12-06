"""Tests for road presence validation (distinguishing clean roads from non-road images)."""

from __future__ import annotations

import unittest

import numpy as np

from ai.road_validator import RoadSurfaceValidator


class RoadValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.validator = RoadSurfaceValidator(enable_context_model=False)

    def test_clean_asphalt_road_is_accepted(self) -> None:
        rng = np.random.default_rng(42)
        # Textured dark gray asphalt with subtle aggregate noise
        road_img = rng.integers(68, 96, size=(480, 640, 3), dtype=np.uint8)
        # Painted white dashed center lane marker
        road_img[240:470, 310:330] = 225
        res = self.validator.validate(road_img)
        self.assertTrue(res.is_road)

    def test_white_document_or_screenshot_returns_road_not_found(self) -> None:
        doc = np.full((480, 640, 3), 250, dtype=np.uint8)
        doc[100:130, 60:580] = 30
        res = self.validator.validate(doc)
        self.assertFalse(res.is_road)
        self.assertIn("Road Not Found", res.reason)

    def test_bright_green_grass_or_colorful_scene_returns_road_not_found(self) -> None:
        rng = np.random.default_rng(7)
        grass = np.zeros((480, 640, 3), dtype=np.uint8)
        grass[:, :, 1] = rng.integers(140, 210, size=(480, 640), dtype=np.uint8)
        grass[:, :, 0] = 25
        grass[:, :, 2] = 30
        res = self.validator.validate(grass)
        self.assertFalse(res.is_road)
        self.assertIn("Road Not Found", res.reason)

    def test_confident_damage_on_partially_occluded_pavement_skips_context_rejection(self) -> None:
        rng = np.random.default_rng(11)
        road_img = rng.integers(68, 96, size=(480, 640, 3), dtype=np.uint8)
        # Simulate roadside grass (<45% colorful) + dark shadow/pothole water, leaving ~36% pavement
        road_img[:, :260, 1] = rng.integers(140, 200, size=(480, 260), dtype=np.uint8)
        road_img[:, :260, 0] = 30
        road_img[:, :260, 2] = 30
        road_img[:, 260:410] = 10
        res = self.validator.validate(road_img, has_confident_damage=True)
        self.assertTrue(res.is_road)

    def test_small_false_positive_context_hit_does_not_reject_paved_road(self) -> None:
        class _FakeBoxes:
            def __init__(self) -> None:
                import torch

                self.xyxy = torch.tensor([[10.0, 10.0, 40.0, 40.0]])
                self.cls = torch.tensor([0.0])

            def __len__(self) -> int:
                return 1

        class _FakeResult:
            def __init__(self) -> None:
                self.boxes = _FakeBoxes()

        class _FakeContextModel:
            names = {0: "dog", 1: "bottle"}

            def __init__(self, cls_id: float) -> None:
                self._cls_id = cls_id

            def predict(self, **kwargs):
                res = _FakeResult()
                res.boxes.cls = res.boxes.cls * 0 + self._cls_id
                return [res]

        rng = np.random.default_rng(99)
        road_img = rng.integers(68, 96, size=(480, 640, 3), dtype=np.uint8)
        road_img[240:470, 310:330] = 225

        validator = RoadSurfaceValidator(enable_context_model=True)
        validator._context_model = _FakeContextModel(cls_id=0.0)  # dog (non-closeup)
        res_dog = validator.validate(road_img)
        self.assertTrue(res_dog.is_road)

        validator._context_model = _FakeContextModel(cls_id=1.0)  # tiny bottle (< 4% area)
        res_bottle = validator.validate(road_img)
        self.assertTrue(res_bottle.is_road)


if __name__ == "__main__":
    unittest.main()
