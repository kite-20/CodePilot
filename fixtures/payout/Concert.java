final class Concert {
    static int remaining(int income, int rent, int people) {
        return Ledger.remainder(income - rent, people);
    }
}
