import java.util.*;

public final class MarketTest {
    public static void main(String[] args) {
        Object actual0 = Market.zone(true,true);
        if (!Objects.equals(actual0, "Cold")) {
            throw new AssertionError("Market case 0: expected " + "Cold" + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
