final class Dues {
    static int bill(int annual, int event, boolean volunteer) {
        return Accounts.net(annual, event, volunteer);
    }
}
