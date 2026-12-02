from itertools import zip_longest

ROWS = 12
COLS = 4
CODE_BASE = "INFOTC4320"


def get_cost_matrix():
    cost_matrix = [[100, 75, 50, 100] for row in range(12)]
    return cost_matrix


def in_range(row, col):
    return (isinstance(row, int) and isinstance(col, int)
            and 0 <= row < ROWS and 0 <= col < COLS)


def build_chart(reservations):
    chart = [[False] * COLS for _ in range(ROWS)]
    for res in reservations:
        if in_range(res.seat_row, res.seat_column):
            chart[res.seat_row][res.seat_column] = True
    return chart


def total_sales(reservations):
    costs = get_cost_matrix()
    return sum(costs[r.seat_row][r.seat_column] for r in reservations
               if in_range(r.seat_row, r.seat_column))


def make_reservation_code(first_name):
    name = first_name.replace(" ", "")
    return "".join(a + b for a, b in zip_longest(name, CODE_BASE, fillvalue=""))
