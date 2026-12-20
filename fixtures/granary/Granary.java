final class Granary {
    static int pay(int gross, int tray) {
        int net = Weighing.net(gross, tray);
        return Settlement.bags(net) * 7;
    }
}
