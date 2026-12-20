import java.util.*;

public final class GranaryRegression {
    public static void main(String[] args) {
        Object actual0 = Granary.pay(2600,200);
        if (!Objects.equals(actual0, 0)) {
            throw new AssertionError("Granary case 0: expected " + 0 + ", got " + actual0);
        }
        Object actual1 = Granary.pay(2600,100);
        if (!Objects.equals(actual1, 7)) {
            throw new AssertionError("Granary case 1: expected " + 7 + ", got " + actual1);
        }
        Object actual2 = Granary.pay(5500,100);
        if (!Objects.equals(actual2, 14)) {
            throw new AssertionError("Granary case 2: expected " + 14 + ", got " + actual2);
        }
        Object actual3 = Granary.pay(9000,1500);
        if (!Objects.equals(actual3, 21)) {
            throw new AssertionError("Granary case 3: expected " + 21 + ", got " + actual3);
        }
        System.out.println("PASS regression");
    }
}
