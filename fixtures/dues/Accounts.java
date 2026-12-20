final class Accounts {
    static int net(int annual, int event, boolean volunteer) {
        return volunteer ? Benefit.half(annual + event) : annual + event;
    }
}
