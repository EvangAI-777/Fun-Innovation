"""Runs the real Ecosystem simulation, without drawing it."""

from .page import run_page


def test_nothing_grows_where_nobody_can_see_or_eat_it():
    outside = run_page("ecosystem.html", """
        let outside = 0;
        for (let i = 0; i < 1500; i++) {
            update();
            outside += plants.filter(p => p.x < 0 || p.y < 0 || p.x > canvas.width || p.y > canvas.height).length;
        }
        return outside;""")
    assert outside == 0


def test_a_species_that_died_out_comes_back():
    back = run_page("ecosystem.html", """
        herbivores = []; predators = [];
        let herd = 0, hunters = 0;
        for (let i = 0; i < 6000 && !(herd && hunters); i++) {
            update();
            herd = herd || (herbivores.length && generation);
            hunters = hunters || (predators.length && generation);
        }
        return [herd, hunters];""")
    assert 0 < back[0] <= back[1], back


def test_the_lesson_really_crashes_the_plants():
    """Also when it starts in a famine, with nothing to crash."""
    worlds = run_page("ecosystem.html", """
        const worlds = [];
        for (let world = 0; world < 20; world++) {
            initWorld(); lessonActive = false; CONFIG.maxEntities.plants = 300; CONFIG.plantGrowthRate = 0.02;
            for (let i = 0; i < world * 60; i++) update();
            if (world % 4 === 0) plants.length = 5;
            const later = []; setTimeout = (step, ms) => later.push(step);
            runLessonMode();
            for (let i = 0; i < 240; i++) update();
            const before = plants.length;
            later[0]();
            for (let i = 0; i < 240; i++) update();
            worlds.push([before, plants.length]);
        }
        return worlds;""")
    assert all(after < before for before, after in worlds), worlds
