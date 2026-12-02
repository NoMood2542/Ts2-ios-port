#include <assert.h>
#include <math.h>
#include <stdio.h>
#include "../renderer/game_coordinates.h"

static void near(float actual, float expected)
{
    assert(fabsf(actual - expected) < 0.02f);
}

int main(void)
{
    float x = -1.0f, y = -1.0f;

    /* iPhone portrait-sized view with a 4:3 logical game viewport. */
    assert(s2_game_view_to_logical(195.0f, 422.0f, 390.0f, 844.0f,
        800, 600, &x, &y));
    near(x, 400.0f); near(y, 300.0f);
    assert(!s2_game_view_to_logical(195.0f, 40.0f, 390.0f, 844.0f,
        800, 600, &x, &y));
    near(y, 0.0f);

    /* Landscape letterbox: reject the left bar, preserve center mapping. */
    assert(s2_game_view_to_logical(422.0f, 195.0f, 844.0f, 390.0f,
        800, 600, &x, &y));
    near(x, 400.0f); near(y, 300.0f);
    assert(!s2_game_view_to_logical(20.0f, 195.0f, 844.0f, 390.0f,
        800, 600, &x, &y));
    near(x, 0.0f);

    /* 16:9 game surface inside an ultrawide view has centered side bars. */
    assert(s2_game_view_to_logical(422.0f, 195.0f, 844.0f, 390.0f,
        800, 450, &x, &y));
    near(x, 400.0f); near(y, 225.0f);
    assert(!s2_game_view_to_logical(10.0f, 195.0f, 844.0f, 390.0f,
        800, 450, &x, &y));

    assert(!s2_game_view_to_logical(NAN, 0.0f, 844.0f, 390.0f,
        800, 450, &x, &y));
    assert(!s2_game_view_to_logical(0.0f, 0.0f, 0.0f, 390.0f,
        800, 450, &x, &y));
    puts("PASS: Android-compatible viewport transform and letterbox rejection");
    return 0;
}
