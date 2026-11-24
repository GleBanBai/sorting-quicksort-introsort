#pragma once
// kill.h — построение «убийственной» последовательности для быстрой
// сортировки с медианой трёх (метод адаптивного противника, McIlroy, 1999,
// «A Killer Adversary for Quicksort»).
//
// Идея: сортируемые элементы получают значения лениво. Пока значение элемента
// не определено («газ»), противник отвечает на сравнения так, чтобы опорный
// элемент оказывался среди наименьших, и разбиение выходило максимально
// несбалансированным. Итоговые значения образуют входной массив, на котором
// обычная реализация делает ~n^2/ k сравнений.

#include <numeric>
#include <vector>

#include "sort.h"

struct Adversary 
{
    std::vector<int> val;
    int gas;
    int nsolid = 0;
    int candidate = 0;

    explicit Adversary(int n) : val(n, n), gas(n) {}

    bool lt(int x, int y) 
    {
        if (val[x] == gas && val[y] == gas) 
        {
            if (x == candidate) val[x] = nsolid++;
            else val[y] = nsolid++;
        }
        if (val[x] == gas) candidate = x;
        else if (val[y] == gas) candidate = y;
        return val[x] < val[y];
    }
};

// Возвращает перестановку чисел 0..n-1, неудобную для quicksort с медианой трёх.
inline std::vector<int> make_killer(int n) 
{
    Adversary adv(n);
    std::vector<int> items(n);
    std::iota(items.begin(), items.end(), 0);
    auto less = [&adv](int x, int y) { return adv.lt(x, y); };
    // Сортируем «элементы» тем же разбиением, что и в introsort, но без защиты по глубине.
    srt::introsort<false>(items.data(), n, less, /*guard=*/false, srt::kThreshold,
        /*final_insertion=*/false);
    for (int i = 0; i < n; ++i)
        if (adv.val[i] == adv.gas) adv.val[i] = adv.nsolid++;
    return adv.val;
}
