import java.util.*;

public final class GranaryTest {
    public static void main(String[] args) {
        Object actual0 = Granary.pay(5300,300);
        if (!Objects.equals(actual0, 14)) {
            throw new AssertionError("Granary case 0: expected " + 14 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
