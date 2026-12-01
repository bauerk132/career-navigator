"""Kyle decision 2026-12-01: the dashboard follows the Dec 2026 job search plan; food roles kept.

Covers food-role eligibility, Philadelphia management-only food jobs, per-city
hourly pay floors, always-excluded employers, and food relevance credit.
"""
import unittest

from career_navigator.eligibility import evaluate
from career_navigator.models import Posting
from career_navigator.policy import Policy
from career_navigator.relevance import score


def posting(title="Line Cook", company="Local Kitchen", location="Pittsburgh, PA",
            details="", pay_text="$20 an hour"):
    return Posting(url="https://x.example/food", title=title, company=company,
                   location=location, details=details, pay_text=pay_text)


def factors(decision):
    return {r.factor: r for r in decision.reasons}


class FoodRoleTests(unittest.TestCase):
    def test_back_of_house_and_management_titles_pass_in_pittsburgh(self):
        titles = ("Cook", "Prep Cook", "Line Cook", "Chef", "Sous Chef", "Kitchen Staff",
                  "Kitchen Manager", "Kitchen Lead", "Banquet Cook", "Catering Manager",
                  "Culinary Supervisor", "Food Service Worker", "Dining Services Aide",
                  "Restaurant Manager", "General Manager", "Assistant General Manager",
                  "AGM", "Shift Leader", "Food Service Shift Supervisor")
        for title in titles:
            with self.subTest(title=title):
                d = evaluate(posting(title=title), Policy())
                self.assertEqual(factors(d)["role"].outcome, "pass")
                self.assertIn("food role kept by the Dec 2026 job search plan", factors(d)["role"].evidence)
                self.assertEqual(d.status, "eligible")

    def test_front_of_house_stays_excluded(self):
        for title in ("Server", "Bartender", "Barista", "Host", "Hostess", "Dishwasher",
                      "Waiter", "Waitress", "Restaurant Server"):
            with self.subTest(title=title):
                d = evaluate(posting(title=title), Policy())
                self.assertEqual(d.status, "rejected")
                self.assertEqual(factors(d)["role"].outcome, "exclude")

    def test_technical_precedence_over_food_terms(self):
        d = evaluate(posting(title="POS Support Technician"), Policy())
        self.assertEqual(factors(d)["role"].outcome, "pass")
        self.assertIn("technical", factors(d)["role"].evidence)


class PhiladelphiaFoodTests(unittest.TestCase):
    def test_plain_philadelphia_cooks_excluded_on_role(self):
        for title in ("Line Cook", "Prep Cook", "Cook"):
            with self.subTest(title=title):
                d = evaluate(posting(title=title, location="Philadelphia, PA", pay_text="$25 an hour"), Policy())
                self.assertEqual(d.status, "rejected")
                self.assertEqual(factors(d)["role"].outcome, "exclude")
                self.assertIn("Philadelphia food jobs: plan keeps management and lead roles only",
                              factors(d)["role"].evidence)

    def test_philadelphia_management_roles_pass(self):
        for title in ("Kitchen Manager", "Kitchen Supervisor", "Kitchen Lead", "Sous Chef",
                      "Executive Chef", "Chef de Cuisine", "Food Service Director", "AGM"):
            with self.subTest(title=title):
                d = evaluate(posting(title=title, location="Philadelphia, PA", pay_text="$25 an hour"), Policy())
                self.assertEqual(factors(d)["role"].outcome, "pass")
                self.assertEqual(d.status, "eligible")

    def test_pittsburgh_keeps_all_back_of_house(self):
        d = evaluate(posting(title="Prep Cook", location="Pittsburgh, PA"), Policy())
        self.assertEqual(d.status, "eligible")


class CityPayFloorTests(unittest.TestCase):
    def test_pittsburgh_line_cook_at_19_passes(self):
        d = evaluate(posting(pay_text="$19 an hour"), Policy())
        self.assertEqual(d.status, "eligible")
        self.assertEqual(factors(d)["pay"].outcome, "pass")

    def test_pittsburgh_floor_is_18_inclusive(self):
        d = evaluate(posting(title="Cook", pay_text="$18 an hour"), Policy())
        self.assertEqual(factors(d)["pay"].outcome, "pass")

    def test_pittsburgh_cook_at_17_excluded_on_pay(self):
        d = evaluate(posting(title="Cook", pay_text="$17 an hour"), Policy())
        self.assertEqual(d.status, "rejected")
        self.assertEqual(factors(d)["pay"].outcome, "exclude")
        self.assertEqual(factors(d)["role"].outcome, "pass")

    def test_philadelphia_kitchen_manager_at_21_passes(self):
        d = evaluate(posting(title="Kitchen Manager", location="Philadelphia, PA", pay_text="$21 an hour"), Policy())
        self.assertEqual(d.status, "eligible")

    def test_philadelphia_kitchen_manager_at_19_excluded_on_pay(self):
        d = evaluate(posting(title="Kitchen Manager", location="Philadelphia, PA", pay_text="$19 an hour"), Policy())
        self.assertEqual(d.status, "rejected")
        self.assertEqual(factors(d)["pay"].outcome, "exclude")
        self.assertEqual(factors(d)["role"].outcome, "pass")

    def test_philadelphia_floor_applies_to_technical_roles_too(self):
        d = evaluate(posting(title="IT Support Technician", location="Philadelphia, PA", pay_text="$19.50 an hour"), Policy())
        self.assertEqual(factors(d)["pay"].outcome, "exclude")

    def test_philadelphia_straddle_still_review(self):
        d = evaluate(posting(title="Kitchen Manager", location="Philadelphia, PA", pay_text="$18 - $25 an hour"), Policy())
        self.assertEqual(d.status, "review")
        self.assertEqual(factors(d)["pay"].outcome, "review")

    def test_remote_help_desk_keeps_default_19_floor(self):
        below = evaluate(posting(title="Help Desk Analyst", location="Remote - Pennsylvania",
                                 pay_text="$18.50 an hour"), Policy())
        self.assertEqual(below.status, "rejected")
        self.assertEqual(factors(below)["pay"].outcome, "exclude")
        at = evaluate(posting(title="Help Desk Analyst", location="Remote - Pennsylvania",
                              pay_text="$19 an hour"), Policy())
        self.assertEqual(at.status, "eligible")

    def test_city_floors_configurable_and_validated(self):
        p = Policy(city_salary_floors_hourly={"Pittsburgh": 25})
        self.assertEqual(p.city_salary_floors_hourly, {"pittsburgh": 25.0})
        d = evaluate(posting(pay_text="$22 an hour"), p)
        self.assertEqual(factors(d)["pay"].outcome, "exclude")
        for bad in ({"pittsburgh": 0}, {"pittsburgh": -1}, {"pittsburgh": "18"}, {"": 18}, {"pittsburgh": True}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    Policy(city_salary_floors_hourly=bad)

    def test_disabled_floor_disables_city_floors(self):
        d = evaluate(posting(pay_text="$10 an hour"), Policy(salary_floor_annual=None))
        self.assertEqual(factors(d)["pay"].outcome, "info")


class ExcludedEmployerTermTests(unittest.TestCase):
    def test_cava_and_bella_notte_excluded(self):
        for company in ("CAVA", "Cava Mezze Grill", "Bella Notte Ristorante", "bella notte pizza", "The Cava Group"):
            with self.subTest(company=company):
                d = evaluate(posting(company=company), Policy())
                self.assertEqual(d.status, "rejected")
                self.assertEqual(factors(d)["employer"].outcome, "exclude")

    def test_whole_word_only(self):
        for company in ("Cavalier Foods", "Excavations Inc", "Bella Notteville"):
            with self.subTest(company=company):
                d = evaluate(posting(company=company), Policy())
                self.assertEqual(factors(d)["employer"].outcome, "pass")

    def test_exact_match_list_still_works_and_terms_configurable(self):
        d = evaluate(posting(company="ACME DINING"), Policy(excluded_employers=("Acme Dining",)))
        self.assertEqual(factors(d)["employer"].outcome, "exclude")
        d = evaluate(posting(company="Cava"), Policy(excluded_employer_terms=()))
        self.assertEqual(factors(d)["employer"].outcome, "pass")


class FoodRelevanceTests(unittest.TestCase):
    def _factor(self, p):
        d = evaluate(p, Policy())
        r = score(p, d, Policy())
        return next(f for f in r.factors if f.name == "technical_alignment")

    def test_food_terms_credited_with_evidence(self):
        f = self._factor(posting(title="Line Cook", details="Busy kitchen, culinary team."))
        self.assertTrue(f.evidence.startswith("posting mentions plan food terms:"))
        for term in ("kitchen", "culinary", "line cook"):
            self.assertIn(term, f.evidence)
        self.assertEqual(f.raw, 1.0)

    def test_scaling_is_hits_over_three(self):
        f = self._factor(posting(title="Kitchen Manager", details="Lead the team."))
        self.assertAlmostEqual(f.raw, 1 / 3)
        self.assertEqual(f.evidence, "posting mentions plan food terms: kitchen")

    def test_technical_posting_unchanged(self):
        f = self._factor(posting(title="IT Support Technician", details="Support Windows systems and networks."))
        self.assertEqual(f.raw, 1.0)
        self.assertTrue(f.evidence.startswith("posting mentions:"))

    def test_no_signal_stays_zero(self):
        f = self._factor(posting(title="Receptionist", details="Greet visitors."))
        self.assertEqual(f.raw, 0.0)
        self.assertEqual(f.evidence, "posting mentions no target technical terms")


if __name__ == "__main__":
    unittest.main()
