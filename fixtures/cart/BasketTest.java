import java.util.*;

public final class BasketTest {
    public static void main(String[] args) {
        Object actual0 = Basket.net(new String[]{"a","a"}, new int[]{2,3});
        if (!Objects.equals(actual0, Map.of("a",5))) {
            throw new AssertionError("Basket case 0: expected " + Map.of("a",5) + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
