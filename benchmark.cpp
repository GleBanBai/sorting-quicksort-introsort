// benchmark.cpp — экспериментальное сравнение Quicksort и introsort.
//
// Методика (см. главу 2 пояснительной записки):
//  * для каждого размера n и типа данных генерируется набор исходных массивов;
//  * каждый исходный массив копируется и последовательно сортируется всеми
//    алгоритмами (Quicksort, introsort, introsort без защиты, std::sort) в случайном
//    порядке; перед каждым запуском сортируется посторонний массив (см. ниже);
//  * измеряется только время вызова функции сортировки (steady_clock), копирование,
//    генерация данных и проверка результата в замер не входят;
//  * число операций (сравнения, обмены) считается отдельным прогоном на тех же данных;
//  * вывод: CSV в stdout, ход выполнения — в stderr.
//
// Запуск: ./bench [--quick] > results.csv        (--quick: уменьшенное число наборов)
//         ./bench --killer-check                 (проверка квадратичности «убийственных» данных)
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <numeric>
#include <random>
#include <string>
#include <vector>
#include <clocale>

#include "kill.h"
#include "sort.h"

using clk = std::chrono::steady_clock;

enum DType { RANDOM, SORTED, REVERSED, NEARLY, FEW_UNIQUE, KILLER, DTYPE_COUNT };
static const char* kTypeName[] = { "random", "sorted", "reversed", "nearly_sorted", "few_unique", "median3_killer" };
static const char* kAlgName[] = { "quicksort", "introsort", "introsort_noguard", "std_sort" };
constexpr int kAlgs = 4;
static const int kSizes[] = { 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000 };

// Время (нс) одного запуска алгоритма ALG на массиве a длины n.
template <int ALG>
static double timed(int* a, long n) 
{
    const auto t0 = clk::now();
    if constexpr (ALG == 0) srt::quicksort<false>(a, n);
    else if constexpr (ALG == 1) srt::introsort<false>(a, n);
    else if constexpr (ALG == 2) srt::introsort<false>(a, n, std::less<int>{}, /*guard=*/false);
    else std::sort(a, a + n);
    const auto t1 = clk::now();
    return std::chrono::duration<double, std::nano>(t1 - t0).count();
}

static srt::Stats counted(int alg, int* a, long n) 
{
    if (alg == 0) return srt::quicksort<true>(a, n);
    if (alg == 1) return srt::introsort<true>(a, n);
    return srt::introsort<true>(a, n, std::less<int>{}, false);
}

struct Cell 
{
    std::vector<double> t;
    double cmp = 0, swp = 0, heap_runs = 0;
    long counted_runs = 0;
};

static void generate(DType type, int n, int idx, std::mt19937_64& rng, std::vector<int>& v,
    const std::vector<int>& killer) 
{
    v.resize(n);
    switch (type) 
    {
    case RANDOM:
        for (auto& x : v) x = static_cast<int>(rng() >> 33);  // 31-битные числа
        break;
    case SORTED: std::iota(v.begin(), v.end(), 0); break;
    case REVERSED:
        for (int i = 0; i < n; ++i) v[i] = n - 1 - i;
        break;
    case NEARLY: 
    {
        std::iota(v.begin(), v.end(), 0);
        const int swaps = std::max(1, n / 100);  // 1% случайных перестановок
        for (int s = 0; s < swaps; ++s) std::swap(v[rng() % n], v[rng() % n]);
        break;
    }
    case FEW_UNIQUE:
        for (auto& x : v) x = static_cast<int>(rng() % 10);  // 10 различных значений
        break;
    case KILLER: v = killer; break;
    default: break;
    }
    (void)idx;
}

static void killer_check()
{
    std::printf("n;killer_comparisons;random_comparisons;killer/n^2\n");
    for (int n : {1000, 2000, 4000, 8000, 16000}) 
    {
        auto k = make_killer(n);
        std::vector<int> a = k;
        auto s = srt::introsort<true>(a.data(), n, std::less<int>{}, false);
        std::mt19937_64 rng(1);
        std::vector<int> r(n);
        for (auto& x : r) x = static_cast<int>(rng() >> 33);
        auto sr = srt::introsort<true>(r.data(), n, std::less<int>{}, false);
        std::printf("%d;%llu;%llu;%.4f\n", n, (unsigned long long)s.cmp, (unsigned long long)sr.cmp,
            double(s.cmp) / (double(n) * n));
    }
}

int main(int argc, char** argv) 
{
    setlocale(LC_ALL, "rus");
    setlocale(LC_NUMERIC, "C");
    bool quick = false;
    for (int i = 1; i < argc; ++i) 
    {
        if (!std::strcmp(argv[i], "--quick")) quick = true;
        if (!std::strcmp(argv[i], "--killer-check")) { killer_check(); return 0; }
    }

    // Накладные расходы самого таймера (две пары вызовов clk::now()).
    {
        double s = 0;
        const int reps = 2000000;
        for (int i = 0; i < reps; ++i) 
        {
            const auto t0 = clk::now();
            const auto t1 = clk::now();
            s += std::chrono::duration<double, std::nano>(t1 - t0).count();
        }
        std::printf("# timer_overhead_ns=%.2f\n", s / reps);
    }
    std::printf("type,n,alg,runs,mean_ns,median_ns,sd_ns,mean_cmp,mean_swp,heap_rate\n");

    // Число наборов данных на каждый размер.
    auto sets_for = [&](DType t) 
        {
        if (t == RANDOM) return quick ? 100 : 1000;
        if (t == NEARLY || t == FEW_UNIQUE) return quick ? 50 : 500;
        return quick ? 20 : 300;  // детерминированные данные: повторы одного и того же набора
        };

    std::mt19937_64 rng(2025);
    std::vector<int> src, expected, buf;
    std::vector<int> junk(512);
    double (* const kTimed[kAlgs])(int*, long) = { timed<0>, timed<1>, timed<2>, timed<3> };

    // Прогрев процессора и кэшей.
    for (int i = 0; i < 200; ++i) {
        generate(RANDOM, 1000, i, rng, src, {});
        buf = src;
        srt::introsort<false>(buf.data(), 1000);
        buf = src;
        srt::quicksort<false>(buf.data(), 1000);
    }

    long bad = 0;
    for (int type = 0; type < DTYPE_COUNT; ++type) 
    {
        for (int n : kSizes) 
        {
            const std::vector<int> killer = (type == KILLER) ? make_killer(n) : std::vector<int>{};
            const bool deterministic = (type == SORTED || type == REVERSED || type == KILLER);
            const int sets = sets_for(static_cast<DType>(type));
            Cell cell[kAlgs];
            for (auto& c : cell) c.t.reserve(sets);

            for (int idx = 0; idx < sets; ++idx) 
            {
                generate(static_cast<DType>(type), n, idx, rng, src, killer);
                expected = src;
                std::sort(expected.begin(), expected.end());

                // Замеры времени: каждый алгоритм получает свежую копию одних и тех же данных.
                // Порядок алгоритмов для каждого набора случаен, а перед каждым запуском
                // сортируется посторонний массив: иначе предсказатель переходов «запоминает»
                // последовательность ветвлений предыдущего запуска на тех же данных,
                // и алгоритм, идущий вторым, оказывается в более выгодных условиях.
                int order[kAlgs] = { 0, 1, 2, 3 };
                std::shuffle(order, order + kAlgs, rng);
                for (int k = 0; k < kAlgs; ++k) 
                {
                    const int alg = order[k];
                    for (auto& x : junk) x = static_cast<int>(rng() >> 33);
                    std::sort(junk.begin(), junk.end());
                    buf = src;
                    cell[alg].t.push_back(kTimed[alg](buf.data(), n));
                    bad += (buf != expected);
                }

                // Счёт операций: для детерминированных данных достаточно одного прогона.
                if (!deterministic || idx == 0) 
                {
                    for (int alg = 0; alg < 3; ++alg) 
                    {
                        buf = src;
                        const srt::Stats s = counted(alg, buf.data(), n);
                        cell[alg].cmp += double(s.cmp);
                        cell[alg].swp += double(s.swp);
                        cell[alg].heap_runs += (s.heap > 0) ? 1 : 0;
                        cell[alg].counted_runs += 1;
                    }
                }
            }

            for (int alg = 0; alg < kAlgs; ++alg) 
            {
                auto& c = cell[alg];
                const double mean = std::accumulate(c.t.begin(), c.t.end(), 0.0) / c.t.size();
                double ss = 0;
                for (double x : c.t) ss += (x - mean) * (x - mean);
                const double sd = std::sqrt(ss / std::max<size_t>(1, c.t.size() - 1));
                std::vector<double> tmp = c.t;
                std::nth_element(tmp.begin(), tmp.begin() + tmp.size() / 2, tmp.end());
                const double med = tmp[tmp.size() / 2];
                if (alg < 3) 
                {
                    std::printf("%s,%d,%s,%zu,%.1f,%.1f,%.1f,%.1f,%.1f,%.4f\n", kTypeName[type], n,
                        kAlgName[alg], c.t.size(), mean, med, sd, c.cmp / c.counted_runs,
                        c.swp / c.counted_runs, c.heap_runs / c.counted_runs);
                }
                else 
                {
                    std::printf("%s,%d,%s,%zu,%.1f,%.1f,%.1f,,,\n", kTypeName[type], n, kAlgName[alg],
                        c.t.size(), mean, med, sd);
                }
            }
            std::fflush(stdout);
            std::fprintf(stderr, "готово: %s n=%d (%d наборов)\n", kTypeName[type], n, sets);
        }
    }
    std::fprintf(stderr, "Ошибок сортировки: %ld\n", bad);
    return bad == 0 ? 0 : 2;
}
