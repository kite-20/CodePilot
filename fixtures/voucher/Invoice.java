final class Invoice {
    static int total(int goods, int voucher, int service) {
        return Coupon.net(goods, voucher, service);
    }
}
