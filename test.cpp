// test.cpp — проверка корректности реализаций на разнообразных входных данных.
#include <algorithm>
#include <cstdio>
#include <numeric>
#include <random>
#include <vector>
#include <clocale>

#include "kill.h"
#include "sort.h"

static int g_cases = 0, g_fail = 0;

static void check(const char* what, std::vector<int> v) 
{
    std::vector<int> expected = v;
    std::sort(expected.begin(), expected.end());
    const long n = static_cast<long>(v.size());

    auto run = [&](const char* name, auto&& f) 
        {
        std::vector<int> a = v;
        f(a.data(), n);
        ++g_cases;
        if (a != expected) {
            ++g_fail;
            std::printf("FAIL: %s, %s, n=%ld\n", name, what, n);
        }
        };
    run("quicksort", [](int* a, long m) { srt::quicksort<false>(a, m); });
    run("introsort", [](int* a, long m) { srt::introsort<false>(a, m); });
    run("introsort_noguard", [](int* a, long m) { srt::introsort<false>(a, m, std::less<int>{}, false); });
    run("quicksort_counted", [](int* a, long m) { srt::quicksort<true>(a, m); });
    run("introsort_counted", [](int* a, long m) { srt::introsort<true>(a, m); });
}

int main() 
{
    setlocale(LC_ALL, "rus");
    std::mt19937_64 rng(12345);

    // 1. Малые размеры 0..80: случайные, из малого числа значений, с отрицательными числами.
    for (int n = 0; n <= 80; ++n)
        for (int rep = 0; rep < 20; ++rep) 
        {
            std::vector<int> v(n);
            for (auto& x : v) x = static_cast<int>(rng() % 2001) - 1000;
            check("small random", v);
            for (auto& x : v) x = static_cast<int>(rng() % 3);
            check("small few unique", v);
        }

    // 2. Структурированные входы разных размеров.
    for (int n : {100, 1000, 3000, 10000}) 
    {
        std::vector<int> v(n);
        std::iota(v.begin(), v.end(), 0);
        check("sorted", v);
        std::reverse(v.begin(), v.end());
        check("reversed", v);
        std::fill(v.begin(), v.end(), 7);
        check("all equal", v);
        for (int i = 0; i < n; ++i) v[i] = std::min(i, n - 1 - i);  // «органные трубы»
        check("organ pipe", v);
        for (auto& x : v) x = static_cast<int>(rng() % 10);
        check("10 unique", v);
        for (auto& x : v) x = static_cast<int>(rng() >> 33);
        check("random", v);
        check("median3 killer", make_killer(n));
    }

    // 3. Большой массив случайных данных.
    {
        std::vector<int> v(300000);
        for (auto& x : v) x = static_cast<int>(rng() >> 33);
        check("large random", v);
    }

    std::printf("Проверено запусков: %d, ошибок: %d\n", g_cases, g_fail);
    return g_fail == 0 ? 0 : 1;
}
