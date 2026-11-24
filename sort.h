#pragma once
// sort.h — реализации Quicksort и Introsort для курсовой работы
// «Сравнительный анализ алгоритмов сортировки: Quicksort и introsort».
//
// Все алгоритмы сортируют массив int по возрастанию. Компаратор и счётчики
// операций передаются через контекст Ctx; при COUNT = false счётчики
// вырезаются на этапе компиляции (if constexpr), поэтому замеры времени
// не включают накладных расходов на подсчёт операций.

#include <climits>
#include <cstdint>
#include <functional>
#include <utility>

namespace srt {

    struct Stats 
    {
        std::uint64_t cmp = 0;   // сравнения элементов
        std::uint64_t swp = 0;   // обмены (swap) и сдвиги элементов
        std::uint64_t heap = 0;  // сколько раз сработал переход на heapsort
    };

    template <bool COUNT, class Less>
    struct Ctx 
    {
        Less less;
        Stats st;
        explicit Ctx(Less l) : less(l) {}
        inline bool lt(int a, int b) 
        {
            if constexpr (COUNT) ++st.cmp;
            return less(a, b);
        }
        inline void sw(int& a, int& b) 
        {
            if constexpr (COUNT) ++st.swp;
            std::swap(a, b);
        }
        inline void note_shift() { if constexpr (COUNT) ++st.swp; }
        inline void note_heap() { if constexpr (COUNT) ++st.heap; }
    };

    // ---------------------------------------------------------------------------
    // Алгоритм А: классический Quicksort с разбиением по схеме Ломуто (как у Кормена,
    // не схема Хоара): опорный элемент — последний в подмассиве, обе части рекурсивно.
    // ---------------------------------------------------------------------------
    template <class X>
    void quicksort_rec(X& cx, int* a, long lo, long hi) 
    {
        if (lo >= hi) return;
        const int pivot = a[hi];
        long i = lo - 1;
        for (long j = lo; j < hi; ++j)
            if (!cx.lt(pivot, a[j]))  // a[j] <= pivot
            {        
                ++i;
                cx.sw(a[i], a[j]);
            }
        cx.sw(a[i + 1], a[hi]);               // опорный элемент встаёт на место
        quicksort_rec(cx, a, lo, i);
        quicksort_rec(cx, a, i + 2, hi);
    }

    template <bool COUNT = false, class Less = std::less<int>>
    Stats quicksort(int* a, long n, Less less = Less{}) 
    {
        Ctx<COUNT, Less> cx(less);
        quicksort_rec(cx, a, 0, n - 1);
        return cx.st;
    }

    // ---------------------------------------------------------------------------
    // Алгоритм Б: introsort (Musser, 1997).
    //   1) быстрая сортировка, опорный элемент — медиана трёх (второй,
    //      средний и последний элементы подмассива), разбиение по схеме Хоара;
    //   2) лимит глубины рекурсии 2*floor(log2 n); при его исчерпании
    //      подмассив досортировывается пирамидальной сортировкой;
    //   3) подмассивы длиной <= 16 не сортируются, а затем весь массив
    //      обрабатывается одним проходом сортировки вставками.
    // ---------------------------------------------------------------------------
    constexpr int kThreshold = 16;

    inline int floor_log2(long n) 
    {
        int k = 0;
        while (n > 1) { n >>= 1; ++k; }
        return k;
    }

    template <class X>
    int* median3(X& cx, int* a, int* b, int* c) 
    {
        if (cx.lt(*a, *b)) 
        {
            if (cx.lt(*b, *c)) return b;
            return cx.lt(*a, *c) ? c : a;
        }
        if (cx.lt(*a, *c)) return a;
        return cx.lt(*b, *c) ? c : b;
    }

    // Разбиение Хоара вокруг медианы трёх; возвращает границу: [first, cut) <= p <= [cut, last)
    template <class X>
    int* partition_m3(X& cx, int* first, int* last) 
    {
        int* mid = first + (last - first) / 2;
        // Медиана трёх: второй, средний и последний элементы. Первый элемент в выборку
        // не входит: после разбиения Хоара опорный элемент остаётся в начале левой
        // части и является её максимумом, и его участие в выборке давало бы
        // сильно несбалансированные разбиения на уже упорядоченных данных.
        cx.sw(*first, *median3(cx, first + 1, mid, last - 1));  // опорный элемент -> first
        const int p = *first;
        int* lo = first + 1;
        int* hi = last;
        for (;;) 
        {
            while (cx.lt(*lo, p)) ++lo;
            --hi;
            while (cx.lt(p, *hi)) --hi;
            if (!(lo < hi)) return lo;
            cx.sw(*lo, *hi);
            ++lo;
        }
    }

    template <class X>
    void sift_down(X& cx, int* a, long i, long n) {
        for (;;) 
        {
            long c = 2 * i + 1;
            if (c >= n) return;
            if (c + 1 < n && cx.lt(a[c], a[c + 1])) ++c;
            if (!cx.lt(a[i], a[c])) return;
            cx.sw(a[i], a[c]);
            i = c;
        }
    }

    template <class X>
    void heapsort(X& cx, int* first, int* last) 
    {
        const long n = last - first;
        for (long i = n / 2 - 1; i >= 0; --i) sift_down(cx, first, i, n);
        for (long end = n - 1; end > 0; --end) 
        {
            cx.sw(first[0], first[end]);
            sift_down(cx, first, 0, end);
        }
    }

    template <class X>
    void intro_loop(X& cx, int* first, int* last, int depth, int threshold) 
    {
        while (last - first > threshold) 
        {
            if (depth == 0) 
            {                       // рекурсия слишком глубока
                cx.note_heap();
                heapsort(cx, first, last);
                return;
            }
            --depth;
            int* cut = partition_m3(cx, first, last);
            intro_loop(cx, cut, last, depth, threshold);  // правая часть — рекурсией
            last = cut;                                   // левая — циклом
        }
    }

    template <class X>
    void insertion_sort(X& cx, int* first, int* last) 
    {
        for (int* i = first + 1; i < last; ++i) 
        {
            const int v = *i;
            int* j = i;
            while (j > first && cx.lt(v, *(j - 1))) 
            {
                *j = *(j - 1);
                --j;
                cx.note_shift();                  // сдвиг элемента учитывается как перемещение
            }
            *j = v;
        }
    }

    template <bool COUNT = false, class Less = std::less<int>>
    Stats introsort(int* a, long n, Less less = Less{}, bool guard = true,
        int threshold = kThreshold, bool final_insertion = true) 
    {
        Ctx<COUNT, Less> cx(less);
        if (n < 2) return cx.st;
        const int depth = guard ? 2 * floor_log2(n) : INT_MAX;  // guard=false — только для эксперимента
        intro_loop(cx, a, a + n, depth, threshold);
        if (final_insertion) insertion_sort(cx, a, a + n);
        return cx.st;
    }

}  // namespace srt
