#pragma once

#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <type_traits>

namespace ragbaar::audio
{

// Bounded MPSC queue: producers never block, and the audio thread is its sole consumer.
template <typename T, std::size_t Capacity>
class CommandQueue
{
    static_assert((Capacity & (Capacity - 1)) == 0, "Capacity must be a power of two");
    static_assert(std::is_trivially_copyable_v<T>, "Queued values must be trivially copyable");
    static_assert(std::atomic<std::size_t>::is_always_lock_free,
                  "The queue requires lock-free size_t atomics");

    struct Cell
    {
        std::atomic<std::size_t> sequence { 0 };
        T value {};
    };

public:
    CommandQueue() noexcept
    {
        for (std::size_t i = 0; i < Capacity; ++i)
            cells_[i].sequence.store(i, std::memory_order_relaxed);
    }

    bool tryPush(const T& value) noexcept
    {
        auto position = enqueuePosition_.load(std::memory_order_relaxed);
        Cell* cell = nullptr;

        for (;;)
        {
            cell = &cells_[position & (Capacity - 1)];
            const auto sequence = cell->sequence.load(std::memory_order_acquire);
            const auto difference = static_cast<std::intptr_t>(sequence)
                                  - static_cast<std::intptr_t>(position);

            if (difference == 0)
            {
                if (enqueuePosition_.compare_exchange_weak(
                        position, position + 1, std::memory_order_relaxed))
                    break;
            }
            else if (difference < 0)
            {
                return false;
            }
            else
            {
                position = enqueuePosition_.load(std::memory_order_relaxed);
            }
        }

        cell->value = value;
        cell->sequence.store(position + 1, std::memory_order_release);
        return true;
    }

    bool hasItems() const noexcept
    {
        return enqueuePosition_.load(std::memory_order_acquire) != dequeuePosition_;
    }

    bool tryPop(T& value) noexcept
    {
        const auto position = dequeuePosition_;
        auto& cell = cells_[position & (Capacity - 1)];
        const auto sequence = cell.sequence.load(std::memory_order_acquire);
        const auto difference = static_cast<std::intptr_t>(sequence)
                              - static_cast<std::intptr_t>(position + 1);

        if (difference != 0)
            return false;

        value = cell.value;
        cell.sequence.store(position + Capacity, std::memory_order_release);
        dequeuePosition_ = position + 1;
        return true;
    }

private:
    alignas(64) std::array<Cell, Capacity> cells_ {};
    alignas(64) std::atomic<std::size_t> enqueuePosition_ { 0 };
    alignas(64) std::size_t dequeuePosition_ = 0;
};

} // namespace ragbaar::audio
