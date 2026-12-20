final class Pricing {
    static int discount(int subtotal) {
        return subtotal * 80 / 100;
    }
    static int holiday(int subtotal) { return subtotal / 2; }
}
